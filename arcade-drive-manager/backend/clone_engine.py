"""
Clone Engine — Wraps robocopy with real-time output parsing and session persistence.
"""
import subprocess
import threading
import json
import os
import time
import re
from datetime import datetime, timedelta

# Session file for resume capability
SESSION_FILE = os.path.join(os.path.dirname(__file__), 'clone_session.json')


class CloneEngine:
    """Manages robocopy clone operations with real-time progress tracking."""

    def __init__(self):
        self.process = None
        self.is_running = False
        self.progress = {
            'percent': 0,
            'speed': 0,
            'eta': '--:--:--',
            'bytesTransferred': 0,
            'totalBytes': 0,
            'filesTransferred': 0,
            'totalFiles': 0,
            'currentFile': '',
            'status': 'idle',  # idle, running, complete, aborted, error
            'startTime': None,
            'log': [],
        }
        self._lock = threading.Lock()
        self._thread = None
        self._listeners = []

    def add_listener(self, callback):
        """Add a progress callback function."""
        self._listeners.append(callback)

    def remove_listener(self, callback):
        """Remove a progress callback."""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify(self):
        """Notify all listeners of progress update."""
        for cb in self._listeners:
            try:
                cb(self.get_progress())
            except Exception:
                pass

    def get_progress(self):
        """Get current clone progress (thread-safe)."""
        with self._lock:
            return dict(self.progress)

    def start_clone(self, source_path, target_path):
        """
        Start a robocopy clone operation.
        
        Args:
            source_path: Source directory (e.g., 'W:\\Arcade Assistant Master Build')
            target_path: Target drive root (e.g., 'E:\\')
        """
        if self.is_running:
            raise RuntimeError("Clone already in progress")

        # First, get source size for progress calculation
        self.progress['totalBytes'] = self._get_dir_size(source_path)
        self.progress['status'] = 'running'
        self.progress['startTime'] = datetime.now().isoformat()
        self.progress['log'] = []
        self.is_running = True

        # Save session for resume
        self._save_session(source_path, target_path)

        # Build robocopy command
        cmd = [
            'robocopy',
            source_path,
            target_path,
            '/MIR',       # Mirror mode
            '/MT:16',     # 16 threads
            '/R:3',       # Retry 3 times
            '/W:5',       # Wait 5 seconds between retries
            '/NP',        # No progress percentage (we calculate our own)
            '/NDL',       # No directory listing
            '/NC',        # No file class
            '/BYTES',     # Show sizes in bytes
            '/TEE',       # Output to console AND log
            '/ETA',       # Show estimated time of arrival
        ]

        # Run in background thread
        self._thread = threading.Thread(
            target=self._run_clone,
            args=(cmd, source_path, target_path),
            daemon=True
        )
        self._thread.start()

    def _run_clone(self, cmd, source_path, target_path):
        """Execute robocopy and parse output in real-time."""
        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            bytes_pattern = re.compile(r'^\s*(\d+)\s+(.+)$')
            start_time = time.time()
            total_bytes_copied = 0

            for line in iter(self.process.stdout.readline, ''):
                if not self.is_running:
                    break

                line = line.rstrip()
                if not line:
                    continue

                with self._lock:
                    # Keep last 200 log entries
                    self.progress['log'].append(line)
                    if len(self.progress['log']) > 200:
                        self.progress['log'] = self.progress['log'][-200:]

                    # Parse file copy lines (format: "  BYTES  filepath")
                    match = bytes_pattern.match(line)
                    if match:
                        file_size = int(match.group(1))
                        file_path = match.group(2).strip()
                        total_bytes_copied += file_size
                        self.progress['filesTransferred'] += 1
                        self.progress['bytesTransferred'] = total_bytes_copied
                        self.progress['currentFile'] = os.path.basename(file_path)

                        # Calculate speed and ETA
                        elapsed = time.time() - start_time
                        if elapsed > 0:
                            speed = total_bytes_copied / elapsed  # bytes/sec
                            self.progress['speed'] = speed / (1024 * 1024)  # MB/s

                            if speed > 0 and self.progress['totalBytes'] > 0:
                                remaining = self.progress['totalBytes'] - total_bytes_copied
                                eta_seconds = remaining / speed
                                self.progress['eta'] = str(timedelta(seconds=int(eta_seconds)))

                        # Calculate percentage
                        if self.progress['totalBytes'] > 0:
                            self.progress['percent'] = min(
                                round((total_bytes_copied / self.progress['totalBytes']) * 100, 1),
                                100
                            )

                self._notify()

            self.process.wait()

            with self._lock:
                if self.is_running:
                    self.progress['status'] = 'complete'
                    self.progress['percent'] = 100
                    self.is_running = False

                    # Post-clone: strip Hidden/System attributes
                    self._fix_attributes(target_path)

            self._notify()

        except Exception as e:
            with self._lock:
                self.progress['status'] = 'error'
                self.progress['log'].append(f'ERROR: {str(e)}')
                self.is_running = False
            self._notify()

    def abort_clone(self):
        """Abort the running clone operation."""
        if self.process and self.is_running:
            self.is_running = False
            try:
                self.process.terminate()
                self.process.wait(timeout=10)
            except Exception:
                self.process.kill()

            with self._lock:
                self.progress['status'] = 'aborted'
                self.progress['log'].append('--- CLONE ABORTED BY USER ---')

            self._notify()
            return True
        return False

    def _get_dir_size(self, path):
        """Get total size of a directory using PowerShell (fast)."""
        try:
            result = subprocess.run(
                ['powershell', '-NoProfile', '-Command',
                 f'(Get-ChildItem "{path}" -Recurse -File -ErrorAction SilentlyContinue | '
                 f'Measure-Object -Property Length -Sum).Sum'],
                capture_output=True, text=True, timeout=120
            )
            size = result.stdout.strip()
            return int(float(size)) if size else 0
        except Exception:
            return 0

    def _fix_attributes(self, target_path):
        """Remove Hidden/System attributes from destination (robocopy copies these from root)."""
        try:
            subprocess.run(
                ['attrib', '-H', '-S', target_path],
                capture_output=True, timeout=10
            )
            self.progress['log'].append('Fixed: removed Hidden/System attributes from destination')
        except Exception:
            pass

    def _save_session(self, source, target):
        """Save clone session for resume capability."""
        session = {
            'source': source,
            'target': target,
            'startedAt': datetime.now().isoformat(),
            'status': 'running',
        }
        try:
            with open(SESSION_FILE, 'w') as f:
                json.dump(session, f, indent=2)
        except Exception:
            pass

    @staticmethod
    def get_saved_session():
        """Check for an incomplete clone session."""
        try:
            if os.path.exists(SESSION_FILE):
                with open(SESSION_FILE) as f:
                    session = json.load(f)
                if session.get('status') == 'running':
                    return session
        except Exception:
            pass
        return None

    @staticmethod
    def clear_session():
        """Clear the saved session file."""
        try:
            if os.path.exists(SESSION_FILE):
                os.remove(SESSION_FILE)
        except Exception:
            pass


# Singleton instance
clone_engine = CloneEngine()
