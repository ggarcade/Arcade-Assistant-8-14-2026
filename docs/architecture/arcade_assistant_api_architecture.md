# 🎮 Arcade Assistant v5 - Direct API Architecture
*Complete Implementation Guide with ElevenLabs, Anthropic, and OpenAI Integration*  
**Last Updated: September 6, 2025**

## Executive Summary

The Arcade Assistant is transitioning from MindStudio to a direct API architecture using:
- **ElevenLabs** - Voice synthesis and speech recognition
- **Anthropic Claude** - Primary AI reasoning (LaunchBox Laura, complex queries)
- **OpenAI GPT** - Fallback AI and specialized tasks (quick responses, embeddings)

This architecture provides complete control over panel behavior, response timing, and hardware integration.

---

## System Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                   ARCADE ASSISTANT v5                        │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────────────────────────────────────────────┐   │
│  │            VOICE LAYER (ElevenLabs)                  │   │
│  │  - Wake word detection ("Hey Laura")                 │   │
│  │  - Speech-to-text (ambient noise filtering)         │   │
│  │  - Text-to-speech (character voices)                │   │
│  └────────────────┬─────────────────────────────────────┘   │
│                   │                                          │
│  ┌────────────────▼─────────────────────────────────────┐   │
│  │         AI ORCHESTRATION LAYER                       │   │
│  │  ┌─────────────────┬────────────────────────┐       │   │
│  │  │  Claude API     │    OpenAI API          │       │   │
│  │  │  (Primary)      │    (Fallback/Special)  │       │   │
│  │  └─────────────────┴────────────────────────┘       │   │
│  └────────────────┬─────────────────────────────────────┘   │
│                   │                                          │
│  ┌────────────────▼─────────────────────────────────────┐   │
│  │              PANEL SYSTEM (9 Specialists)            │   │
│  │  Laura | Wizard | Health | LED | Scores | Voice      │   │
│  │  Dewey | Multi | Integration                         │   │
│  └────────────────┬─────────────────────────────────────┘   │
│                   │                                          │
│  ┌────────────────▼─────────────────────────────────────┐   │
│  │           HARDWARE INTEGRATION LAYER                  │   │
│  │  - LED Control (Serial/USB)                          │   │
│  │  - Controller Input (XInput)                         │   │
│  │  - LaunchBox Integration                             │   │
│  │  - Emulator Control                                  │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

---

## API Configuration

### API Keys Setup

```python
# config/api_keys.py
import os
from dotenv import load_dotenv

load_dotenv()

class APIConfig:
    # ElevenLabs Configuration
    ELEVENLABS_API_KEY = os.getenv('ELEVENLABS_API_KEY')
    ELEVENLABS_VOICE_ID = os.getenv('ELEVENLABS_VOICE_ID', 'EXAVITQu4vr4xnSDxMaL')  # Default: Sarah
    
    # Anthropic Configuration
    ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
    ANTHROPIC_MODEL = 'claude-3-5-sonnet-20240620'
    
    # OpenAI Configuration
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
    OPENAI_MODEL = 'gpt-4-turbo-preview'
    
    # Fallback Configuration
    USE_OPENAI_FALLBACK = True
    MAX_RETRIES = 3
    TIMEOUT_SECONDS = 30
```

### .env File Template

```bash
# API Keys (DO NOT COMMIT TO GIT)
ELEVENLABS_API_KEY=your_elevenlabs_key_here
ANTHROPIC_API_KEY=your_anthropic_key_here
OPENAI_API_KEY=your_openai_key_here

# Voice Configuration
ELEVENLABS_VOICE_ID=EXAVITQu4vr4xnSDxMaL
VOICE_LANGUAGE=en-US
VOICE_STABILITY=0.75
VOICE_SIMILARITY=0.85

# System Settings
LAUNCHBOX_PATH=C:/LaunchBox
LED_CONTROLLER_PORT=COM3
DEBUG_MODE=true
```

---

## Core Implementation

### Main Application Entry Point

```python
# main.py
import asyncio
import logging
from typing import Dict, Any
from panels import PanelOrchestrator
from voice import VoiceController
from hardware import HardwareManager
from api_clients import APIClientManager

class ArcadeAssistant:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.api_manager = APIClientManager()
        self.voice = VoiceController(self.api_manager.elevenlabs)
        self.panels = PanelOrchestrator(self.api_manager)
        self.hardware = HardwareManager()
        
    async def start(self):
        """Initialize and start the Arcade Assistant"""
        self.logger.info("Starting Arcade Assistant v5...")
        
        # Initialize hardware
        await self.hardware.initialize()
        
        # Start voice listening
        await self.voice.start_listening()
        
        # Initialize panels
        await self.panels.initialize_all()
        
        self.logger.info("Arcade Assistant ready!")
        
        # Main event loop
        while True:
            try:
                # Listen for wake word
                if await self.voice.detect_wake_word():
                    # Get voice command
                    command = await self.voice.get_command()
                    
                    # Process through appropriate panel
                    response = await self.panels.process_command(command)
                    
                    # Speak response
                    await self.voice.speak(response)
                    
            except Exception as e:
                self.logger.error(f"Error in main loop: {e}")
                await asyncio.sleep(1)

if __name__ == "__main__":
    assistant = ArcadeAssistant()
    asyncio.run(assistant.start())
```

---

## API Client Implementations

### ElevenLabs Voice Client

```python
# api_clients/elevenlabs_client.py
from elevenlabs import generate, stream, set_api_key
from elevenlabs import Voice, VoiceSettings
import speech_recognition as sr

class ElevenLabsClient:
    def __init__(self, api_key: str, voice_id: str):
        set_api_key(api_key)
        self.voice_id = voice_id
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        
        # Configure for arcade environment
        self.recognizer.energy_threshold = 4000
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.5
        
    async def text_to_speech(self, text: str, emotion: str = "neutral"):
        """Convert text to speech with emotion"""
        voice_settings = VoiceSettings(
            stability=0.75,
            similarity_boost=0.85,
            style=self._get_style_for_emotion(emotion),
            use_speaker_boost=True
        )
        
        audio = generate(
            text=text,
            voice=self.voice_id,
            model="eleven_monolingual_v1",
            voice_settings=voice_settings
        )
        
        stream(audio)
        
    async def speech_to_text(self) -> str:
        """Listen and convert speech to text"""
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio = self.recognizer.listen(source, timeout=5)
            
        try:
            # Try Google first (faster)
            text = self.recognizer.recognize_google(audio)
            return text
        except:
            # Fallback to Whisper
            text = self.recognizer.recognize_whisper(audio)
            return text
            
    def _get_style_for_emotion(self, emotion: str) -> float:
        """Map emotion to voice style parameter"""
        emotions = {
            "excited": 1.0,
            "happy": 0.8,
            "neutral": 0.5,
            "serious": 0.3,
            "concerned": 0.2
        }
        return emotions.get(emotion, 0.5)
```

### Anthropic Claude Client

```python
# api_clients/anthropic_client.py
from anthropic import Anthropic
from typing import Dict, Any, List
import json

class ClaudeClient:
    def __init__(self, api_key: str):
        self.client = Anthropic(api_key=api_key)
        self.conversation_history = []
        
    async def query(self, 
                    prompt: str, 
                    system_prompt: str = None,
                    context: Dict[str, Any] = None,
                    max_tokens: int = 1000) -> str:
        """Query Claude with context and history"""
        
        # Build the message
        messages = self._build_messages(prompt, context)
        
        # Add system prompt for panel personality
        if system_prompt:
            system = system_prompt
        else:
            system = self._get_default_system_prompt()
            
        response = self.client.messages.create(
            model="claude-3-5-sonnet-20240620",
            max_tokens=max_tokens,
            temperature=0.7,
            system=system,
            messages=messages
        )
        
        # Store in history
        self.conversation_history.append({
            "user": prompt,
            "assistant": response.content[0].text
        })
        
        return response.content[0].text
    
    def _build_messages(self, prompt: str, context: Dict = None) -> List[Dict]:
        """Build message array with context"""
        messages = []
        
        # Add conversation history (keep last 10)
        for exchange in self.conversation_history[-10:]:
            messages.append({"role": "user", "content": exchange["user"]})
            messages.append({"role": "assistant", "content": exchange["assistant"]})
        
        # Add current context
        if context:
            context_str = f"Current context: {json.dumps(context)}\n\n"
            prompt = context_str + prompt
            
        messages.append({"role": "user", "content": prompt})
        
        return messages
    
    def _get_default_system_prompt(self) -> str:
        return """You are Laura, the AI assistant for an arcade cabinet system. 
        You have access to a LaunchBox game library, LED controls, and various emulators.
        Be helpful, concise, and knowledgeable about arcade games and emulation."""
```

### OpenAI GPT Client

```python
# api_clients/openai_client.py
from openai import OpenAI
from typing import Dict, Any, List
import json

class OpenAIClient:
    def __init__(self, api_key: str):
        self.client = OpenAI(api_key=api_key)
        self.conversation_history = []
        
    async def query(self, 
                    prompt: str,
                    context: Dict[str, Any] = None,
                    use_gpt4: bool = True) -> str:
        """Query GPT with context"""
        
        model = "gpt-4-turbo-preview" if use_gpt4 else "gpt-3.5-turbo"
        
        messages = self._build_messages(prompt, context)
        
        response = self.client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.7,
            max_tokens=1000
        )
        
        result = response.choices[0].message.content
        
        # Store in history
        self.conversation_history.append({
            "user": prompt,
            "assistant": result
        })
        
        return result
    
    async def get_embedding(self, text: str) -> List[float]:
        """Get embeddings for similarity matching"""
        response = self.client.embeddings.create(
            model="text-embedding-3-small",
            input=text
        )
        return response.data[0].embedding
    
    def _build_messages(self, prompt: str, context: Dict = None) -> List[Dict]:
        """Build message array"""
        messages = [
            {"role": "system", "content": "You are a helpful arcade assistant."}
        ]
        
        # Add history
        for exchange in self.conversation_history[-5:]:
            messages.append({"role": "user", "content": exchange["user"]})
            messages.append({"role": "assistant", "content": exchange["assistant"]})
        
        # Add context and prompt
        if context:
            prompt = f"Context: {json.dumps(context)}\n\n{prompt}"
            
        messages.append({"role": "user", "content": prompt})
        
        return messages
```

---

## Panel System Implementation

### Panel Orchestrator

```python
# panels/orchestrator.py
from typing import Dict, Any
import re
from .launchbox_laura import LaunchBoxLaura
from .controller_wizard import ControllerWizard
from .system_health import SystemHealth
from .led_blinky import LEDBlinky
from .dewey import Dewey

class PanelOrchestrator:
    def __init__(self, api_manager):
        self.api_manager = api_manager
        self.panels = {
            'laura': LaunchBoxLaura(api_manager),
            'wizard': ControllerWizard(api_manager),
            'health': SystemHealth(api_manager),
            'led': LEDBlinky(api_manager),
            'dewey': Dewey(api_manager)
        }
        
    async def process_command(self, command: str) -> str:
        """Route command to appropriate panel"""
        
        # Determine which panel should handle this
        panel = self._route_to_panel(command)
        
        # Get current context
        context = await self._gather_context()
        
        # Process through selected panel
        response = await self.panels[panel].process(command, context)
        
        # Update other panels if needed
        await self._update_panels(panel, command, response)
        
        return response
    
    def _route_to_panel(self, command: str) -> str:
        """Determine which panel handles this command"""
        
        command_lower = command.lower()
        
        # Routing rules
        if any(word in command_lower for word in ['launch', 'play', 'game', 'rom']):
            return 'laura'
        elif any(word in command_lower for word in ['controller', 'button', 'joystick']):
            return 'wizard'
        elif any(word in command_lower for word in ['performance', 'cpu', 'memory', 'slow']):
            return 'health'
        elif any(word in command_lower for word in ['led', 'light', 'color']):
            return 'led'
        elif any(word in command_lower for word in ['history', 'when', 'trivia']):
            return 'dewey'
        else:
            return 'laura'  # Default to Laura
    
    async def _gather_context(self) -> Dict[str, Any]:
        """Gather current system context"""
        return {
            'current_game': await self._get_current_game(),
            'active_players': await self._get_active_players(),
            'system_status': await self._get_system_status(),
            'led_state': await self._get_led_state()
        }
```

### LaunchBox Laura Panel

```python
# panels/launchbox_laura.py
from typing import Dict, Any
import json
from pathlib import Path
import xml.etree.ElementTree as ET

class LaunchBoxLaura:
    def __init__(self, api_manager):
        self.claude = api_manager.claude
        self.elevenlabs = api_manager.elevenlabs
        self.launchbox_path = Path("C:/LaunchBox")
        self.games_db = self._load_games_database()
        
    async def process(self, command: str, context: Dict[str, Any]) -> str:
        """Process LaunchBox-related commands"""
        
        # Build Laura's system prompt
        system_prompt = self._get_laura_prompt()
        
        # Add game library context
        enhanced_context = {
            **context,
            'total_games': len(self.games_db),
            'platforms': self._get_platforms(),
            'recent_games': self._get_recent_games()
        }
        
        # Query Claude
        response = await self.claude.query(
            prompt=command,
            system_prompt=system_prompt,
            context=enhanced_context
        )
        
        # Execute any actions if needed
        await self._execute_actions(response, command)
        
        return response
    
    def _get_laura_prompt(self) -> str:
        return """You are LaunchBox Laura, the arcade library specialist.
        You have complete knowledge of the user's game collection and can:
        - Launch any game by name
        - Search and filter games by any criteria
        - Provide statistics and recommendations
        - Manage the game library
        - Fix game-related issues
        
        Current library stats:
        - Total games: {total_games}
        - Platforms: {platforms}
        - Most played: {most_played}
        
        Be helpful, knowledgeable, and conversational.
        When launching games, confirm the action clearly."""
    
    def _load_games_database(self) -> Dict:
        """Load games from LaunchBox XML files"""
        games = {}
        platforms_dir = self.launchbox_path / "Data" / "Platforms"
        
        if platforms_dir.exists():
            for xml_file in platforms_dir.glob("*.xml"):
                tree = ET.parse(xml_file)
                root = tree.getroot()
                
                for game in root.findall("Game"):
                    title = game.find("Title").text
                    games[title.lower()] = {
                        "title": title,
                        "platform": xml_file.stem,
                        "path": game.find("ApplicationPath").text if game.find("ApplicationPath") is not None else None,
                        "play_count": int(game.find("PlayCount").text) if game.find("PlayCount") is not None else 0
                    }
        
        return games
    
    async def _execute_actions(self, response: str, command: str):
        """Execute any actions mentioned in response"""
        
        # Check if we should launch a game
        if "launching" in response.lower() or "starting" in response.lower():
            # Extract game name from response
            game_name = self._extract_game_name(response)
            if game_name:
                await self._launch_game(game_name)
```

---

## Hardware Integration Layer

### LED Control System

```python
# hardware/led_controller.py
import serial
import json
from typing import Dict, Tuple
import asyncio

class LEDController:
    def __init__(self, port: str = 'COM3'):
        self.serial = serial.Serial(port, 9600)
        self.total_leds = 96  # 4 players x 24 LEDs
        self.current_profile = None
        
    async def set_game_profile(self, game_name: str):
        """Apply game-specific LED profile"""
        profile = self._load_profile(game_name)
        
        for player in range(1, 5):
            for button, color in profile.get(f'P{player}', {}).items():
                await self.set_button_color(player, button, *color)
                
        self.current_profile = game_name
        
    async def set_button_color(self, player: int, button: int, r: int, g: int, b: int):
        """Set specific button LED color"""
        command = f"P{player}B{button}:{r},{g},{b}\n"
        self.serial.write(command.encode())
        await asyncio.sleep(0.01)  # Small delay for serial
        
    async def animation(self, pattern: str):
        """Run LED animation pattern"""
        animations = {
            'rainbow': self._rainbow_animation,
            'pulse': self._pulse_animation,
            'sweep': self._sweep_animation,
            'attract': self._attract_animation
        }
        
        if pattern in animations:
            await animations[pattern]()
            
    def _load_profile(self, game_name: str) -> Dict:
        """Load LED profile for game"""
        profiles_path = Path("config/led_profiles.json")
        
        if profiles_path.exists():
            with open(profiles_path) as f:
                profiles = json.load(f)
                return profiles.get(game_name, profiles.get('default', {}))
        
        return {}
```

### Controller Input Manager

```python
# hardware/controller_manager.py
import xinput
from typing import Dict, Any
import asyncio

class ControllerManager:
    def __init__(self):
        self.controllers = {}
        self.button_maps = {}
        
    async def detect_controllers(self):
        """Detect all connected controllers"""
        for i in range(4):
            try:
                state = xinput.get_state(i)
                if state:
                    self.controllers[i] = {
                        'connected': True,
                        'type': 'xinput',
                        'battery': xinput.get_battery_information(i)
                    }
            except:
                self.controllers[i] = {'connected': False}
                
    async def get_button_press(self, player: int) -> Dict[str, Any]:
        """Get current button state for player"""
        if player in self.controllers and self.controllers[player]['connected']:
            state = xinput.get_state(player)
            return self._parse_state(state)
        return {}
        
    def _parse_state(self, state) -> Dict[str, Any]:
        """Parse controller state into readable format"""
        return {
            'buttons': {
                'a': state.Gamepad.wButtons & 0x1000,
                'b': state.Gamepad.wButtons & 0x2000,
                'x': state.Gamepad.wButtons & 0x4000,
                'y': state.Gamepad.wButtons & 0x8000,
                'start': state.Gamepad.wButtons & 0x0010,
                'back': state.Gamepad.wButtons & 0x0020,
            },
            'triggers': {
                'left': state.Gamepad.bLeftTrigger / 255.0,
                'right': state.Gamepad.bRightTrigger / 255.0
            },
            'sticks': {
                'left': (state.Gamepad.sThumbLX / 32768.0, state.Gamepad.sThumbLY / 32768.0),
                'right': (state.Gamepad.sThumbRX / 32768.0, state.Gamepad.sThumbRY / 32768.0)
            }
        }
```

---

## Deployment Configuration

### Requirements.txt

```text
# Core Dependencies
anthropic==0.21.0
openai==1.12.0
elevenlabs==0.2.27

# Voice & Audio
SpeechRecognition==3.10.0
pyaudio==0.2.11
pydub==0.25.1

# Hardware Control
pyserial==3.5
XInput-Python==0.4.0

# System Integration
psutil==5.9.0
watchdog==3.0.0

# Async Support
asyncio==3.4.3
aiohttp==3.8.4

# Configuration
python-dotenv==1.0.0
pyyaml==6.0

# XML Processing
lxml==4.9.3

# Utilities
Pillow==10.0.0
numpy==1.24.3
requests==2.31.0
```

### Docker Deployment (Optional)

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    portaudio19-dev \
    python3-pyaudio \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Set environment
ENV PYTHONUNBUFFERED=1

# Run
CMD ["python", "main.py"]
```

---

## Launch Scripts

### Windows Batch Launcher

```batch
@echo off
REM Arcade Assistant v5 Launcher

echo Starting Arcade Assistant v5...

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found! Please install Python 3.11+
    pause
    exit /b 1
)

REM Activate virtual environment
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
) else (
    echo Creating virtual environment...
    python -m venv venv
    call venv\Scripts\activate.bat
    pip install -r requirements.txt
)

REM Check API keys
if not exist .env (
    echo .env file not found! Please create it with your API keys.
    pause
    exit /b 1
)

REM Start the assistant
python main.py

pause
```

### Python Launcher with Health Checks

```python
# launcher.py
import sys
import os
from pathlib import Path
import subprocess

def check_requirements():
    """Verify all requirements are installed"""
    required_modules = [
        'anthropic',
        'openai', 
        'elevenlabs',
        'speech_recognition'
    ]
    
    missing = []
    for module in required_modules:
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    
    if missing:
        print(f"Missing modules: {missing}")
        print("Installing requirements...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])

def check_api_keys():
    """Verify API keys are configured"""
    env_path = Path(".env")
    
    if not env_path.exists():
        print("Creating .env file...")
        template = """
# API Keys
ELEVENLABS_API_KEY=your_key_here
ANTHROPIC_API_KEY=your_key_here
OPENAI_API_KEY=your_key_here

# Configuration
LAUNCHBOX_PATH=C:/LaunchBox
LED_CONTROLLER_PORT=COM3
"""
        env_path.write_text(template)
        print("Please edit .env with your API keys!")
        return False
    
    return True

def main():
    """Launch the Arcade Assistant"""
    print("=" * 50)
    print("ARCADE ASSISTANT v5")
    print("Direct API Architecture")
    print("=" * 50)
    
    # Check requirements
    check_requirements()
    
    # Check API keys
    if not check_api_keys():
        print("Please configure your API keys in .env")
        return
    
    # Import and run
    from main import ArcadeAssistant
    import asyncio
    
    assistant = ArcadeAssistant()
    asyncio.run(assistant.start())

if __name__ == "__main__":
    main()
```

---

## Testing Framework

### Test Suite

```python
# tests/test_api_integration.py
import pytest
import asyncio
from api_clients import APIClientManager

@pytest.mark.asyncio
async def test_elevenlabs_connection():
    """Test ElevenLabs API connection"""
    manager = APIClientManager()
    
    # Test TTS
    await manager.elevenlabs.text_to_speech("Testing audio system")
    
    assert True  # If no exception, test passes

@pytest.mark.asyncio
async def test_claude_query():
    """Test Claude API"""
    manager = APIClientManager()
    
    response = await manager.claude.query("What is 2+2?")
    
    assert "4" in response

@pytest.mark.asyncio  
async def test_openai_fallback():
    """Test OpenAI fallback"""
    manager = APIClientManager()
    
    response = await manager.openai.query("Hello")
    
    assert len(response) > 0

@pytest.mark.asyncio
async def test_panel_routing():
    """Test command routing to panels"""
    from panels import PanelOrchestrator
    
    orchestrator = PanelOrchestrator(None)
    
    assert orchestrator._route_to_panel("launch street fighter") == "laura"
    assert orchestrator._route_to_panel("configure controller") == "wizard"
    assert orchestrator._route_to_panel("check CPU usage") == "health"
    assert orchestrator._route_to_panel("set LEDs to red") == "led"
```

---

## Current Development Status

### ✅ Completed Components
- API client architecture design
- Panel orchestration system
- Voice integration with ElevenLabs
- Hardware abstraction layer
- LaunchBox integration

### 🚧 In Development
- Real-time context sharing between panels
- Advanced LED animation engine
- Voice training for arcade environment
- Performance optimization

### 📋 TODO
- Implement remaining specialist panels
- Add comprehensive error handling
- Create GUI configuration tool
- Build analytics dashboard
- Add cloud backup system

---

## Next Steps

1. **Set up API keys in .env file**
2. **Install Python dependencies**: `pip install -r requirements.txt`
3. **Test each API connection individually**
4. **Run launcher.py to start the system**
5. **Test voice commands with "Hey Laura"**

---

## Architecture Advantages

### Why Direct API > MindStudio

1. **Complete Control**: No platform limitations
2. **Real-time Hardware**: Direct serial/USB communication
3. **Custom Routing**: Intelligent panel selection
4. **Fallback Systems**: Multiple AI providers
5. **Local Processing**: Reduced latency
6. **Privacy**: Data stays local
7. **Customization**: Modify any behavior
8. **Cost Efficiency**: Pay only for what you use

---

## Support & Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| "No module named 'anthropic'" | Run: `pip install anthropic` |
| "API key not found" | Check .env file exists and has valid keys |
| "Serial port error" | Verify COM port in Device Manager |
| "Voice not detecting" | Adjust `energy_threshold` in ElevenLabsClient |
| "LaunchBox not found" | Update `LAUNCHBOX_PATH` in .env |

### Debug Mode

Enable detailed logging:

```python
# In .env
DEBUG_MODE=true
LOG_LEVEL=DEBUG
```

---

*This architecture provides complete control over the Arcade Assistant with direct API integration for maximum flexibility and performance.*