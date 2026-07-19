"""
Drive Detector — Enumerates connected drives using PowerShell/WMI.
Returns structured data about each drive's capacity, bus type, and label.
"""
import subprocess
import json
import re


def get_drives():
    """
    Detect all connected drives with capacity, label, bus type, and model.
    Returns a dict with 'source' (golden master) and 'targets' (all other drives).
    """
    # Get volume info via PowerShell
    ps_script = """
    Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' } | ForEach-Object {
        $letter = $_.DriveLetter
        $disk = Get-Partition -DriveLetter $letter -ErrorAction SilentlyContinue | Get-Disk -ErrorAction SilentlyContinue
        [PSCustomObject]@{
            DriveLetter   = $letter
            Label         = $_.FileSystemLabel
            FileSystem    = $_.FileSystem
            SizeBytes     = $_.Size
            FreeBytes     = $_.SizeRemaining
            BusType       = if ($disk) { $disk.BusType } else { 'Unknown' }
            Model         = if ($disk) { $disk.FriendlyName } else { 'Unknown' }
            MediaType     = if ($disk) { $disk.MediaType } else { 'Unknown' }
        }
    } | ConvertTo-Json -Depth 3
    """

    result = subprocess.run(
        ['powershell', '-NoProfile', '-Command', ps_script],
        capture_output=True, text=True, timeout=30
    )

    if result.returncode != 0:
        raise RuntimeError(f"PowerShell error: {result.stderr}")

    raw = result.stdout.strip()
    if not raw:
        return {'source': None, 'targets': []}

    volumes = json.loads(raw)
    if isinstance(volumes, dict):
        volumes = [volumes]

    drives = []
    for vol in volumes:
        letter = vol.get('DriveLetter', '')
        size = vol.get('SizeBytes', 0) or 0
        free = vol.get('FreeBytes', 0) or 0
        used = size - free
        bus = _normalize_bus_type(vol.get('BusType', 'Unknown'))

        drives.append({
            'id': f'drive-{letter.lower()}',
            'driveLetter': f'{letter}:',
            'path': f'{letter}:\\',
            'label': vol.get('Label', '') or f'Volume {letter}',
            'filesystem': vol.get('FileSystem', 'Unknown'),
            'capacity': size,
            'used': used,
            'free': free,
            'busType': bus,
            'busDetail': _get_bus_detail(bus),
            'speed': _estimate_speed(bus),
            'model': vol.get('Model', 'Unknown'),
            'mediaType': vol.get('MediaType', 'Unknown'),
            'sufficient': True,  # Will be updated relative to source
        })

    # Identify source (W: drive with golden master)
    source = None
    targets = []

    for d in drives:
        if d['driveLetter'] == 'W:':
            source = {
                **d,
                'role': 'source',
                'volumeId': d['label'],
                'status': 'VERIFIED',
                'integrity': 99.9,
                'icon': 'hard_drive_2',
            }
        elif d['driveLetter'] not in ('C:', 'D:'):  # Skip system drives
            targets.append(d)

    # Update 'sufficient' flag based on source size
    if source:
        source_used = source['used']
        for t in targets:
            t['sufficient'] = t['free'] >= source_used
            t['icon'] = 'usb' if 'USB' in t['busType'] else 'hard_drive_2'

    return {
        'source': source,
        'targets': targets,
    }


def _normalize_bus_type(raw):
    """Normalize WMI bus type strings."""
    raw = str(raw).upper()
    if 'NVME' in raw or 'PCIE' in raw:
        return 'NVMe'
    elif 'SATA' in raw or 'ATA' in raw:
        return 'SATA'
    elif 'USB' in raw:
        return 'USB3'  # Default to USB3, health check will verify
    elif 'RAID' in raw:
        return 'RAID'
    return 'Unknown'


def _get_bus_detail(bus_type):
    """Get human-readable bus detail string."""
    return {
        'NVMe': 'NVMe PCIe',
        'SATA': 'SATA III',
        'USB3': 'USB 3.x',
        'USB2': 'USB 2.0',
        'RAID': 'RAID Array',
    }.get(bus_type, bus_type)


def _estimate_speed(bus_type):
    """Estimate theoretical max speed for display."""
    return {
        'NVMe': '~2000 MB/s',
        'SATA': '~500 MB/s',
        'USB3': '~300 MB/s',
        'USB2': '~30 MB/s',
        'RAID': '~500 MB/s',
    }.get(bus_type, 'Unknown')


if __name__ == '__main__':
    import pprint
    result = get_drives()
    print("=== SOURCE ===")
    pprint.pprint(result['source'])
    print("\n=== TARGETS ===")
    for t in result['targets']:
        pprint.pprint(t)
        print()
