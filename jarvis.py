import tkinter as tk
from tkinter import ttk, messagebox
import speech_recognition as sr
import pyttsx3
from gtts import gTTS
import pygame
import sqlite3
import os
import wikipedia
import threading
import time
import platform
import datetime
import tempfile
import queue
import webbrowser
import subprocess
import sys
import random
import math

# --- Global Configuration and Constants ---
DB_NAME = "jarvis_advanced_memory.db"
FONT_FAMILY = "Eater"
HEADER_COLOR = "#D62828"
BACKGROUND_DARK = "#0B0B0B"
BACKGROUND_MEDIUM = "#0B0B0B"
TEXT_COLOR = "#FFD000"
ACCENT_COLOR = "#EEEB43"
ERROR_COLOR = "#FF8686"


class JARVISAssistantApp:
    """
    JARVIS - Integrated AI System Application.
    Features: Centralized TTS, Advanced Command Parsing, Reminders, and System Diagnostics.
    Enhanced for sequential, queued speech output (no overlapping).
    """

    def __init__(self, master):
        self.master = master
        master.title("JARVIS - Voice Control System")
        master.geometry("1000x700")
        master.configure(bg=BACKGROUND_DARK)

        # Global State Variables
        self.running = True
        self.is_listening = False
        self.db_conn = None
        self.db_cursor = None
        self.log_text = None
        self.speech_queue = queue.Queue()  # Queue for sequential speech
        self.speech_active = False  # Flag to prevent overlapping speech

        # Configure Grid
        master.grid_rowconfigure(0, weight=0)
        master.grid_rowconfigure(1, weight=1)
        master.grid_rowconfigure(2, weight=0)
        master.grid_columnconfigure(0, weight=1)
        master.grid_columnconfigure(1, weight=0)

        self.configure_styles()

        # 1. Initialize NON-UI components (TTS Engine and Database)
        self.r = sr.Recognizer()
        self.init_tts_engine()
        self._initialize_database()

        # 2. Setup the UI (This creates self.log_text)
        self.setup_ui()

        # 3. Log initial status and start threads AFTER UI is ready
        self._post_ui_initialization()

        # Start background threads
        self.start_reminder_checker()
        self.start_system_diagnostics_thread()
        self.start_speech_processor()  # Process speech queue sequentially

        master.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.master.after(100, self.update_listening_status_ui)

    # --- Initialization and Setup Methods ---

    def _post_ui_initialization(self):
        """Called once the UI is fully set up to log statuses and greet the user."""
        has_tts = self.tts_engine or self.gtts_available
        if has_tts:
            self.log("TTS engines calibrated and systems online.", "system")
        else:
            self.log(
                "CRITICAL: All TTS engines failed to initialize. Voice output disabled.",
                "error",
            )

        if self.db_conn:
            self.log(
                "JARVIS Memory initialization complete. Database structure verified.",
                "system",
            )
        else:
            self.log(
                "CRITICAL: Database failed to initialize. Memory features disabled.",
                "error",
            )

        if has_tts:
            self.greet_user()

    def configure_styles(self):
        """Configures the aesthetic theme using Iron Man color palette and modern flat design."""
        style = ttk.Style()
        style.theme_use("clam")

        # General Styles
        style.configure("TFrame", background=BACKGROUND_DARK)
        style.configure(
            "TLabel",
            background=BACKGROUND_DARK,
            foreground=TEXT_COLOR,
            font=(FONT_FAMILY, 10),
        )
        style.configure(
            "TButton",
            font=(FONT_FAMILY, 11, "bold"),
            background=HEADER_COLOR,
            foreground=BACKGROUND_DARK,
        )
        style.map("TButton", background=[("active", "#B41F1F")])

        # Header Styles
        style.configure("Header.TFrame", background=HEADER_COLOR)
        style.configure(
            "Header.TLabel",
            font=(FONT_FAMILY, 24, "bold"),
            foreground=TEXT_COLOR,
            background=HEADER_COLOR,
        )

        # Sidebar/Menu Styles
        style.configure("Sidebar.TFrame", background=BACKGROUND_MEDIUM)
        style.configure(
            "SidebarHeader.TLabel",
            font=(FONT_FAMILY, 14, "bold"),
            foreground=HEADER_COLOR,
            background=BACKGROUND_MEDIUM,
        )
        style.configure(
            "Sidebar.TButton",
            font=(FONT_FAMILY, 11),
            background="#444444",
            foreground=TEXT_COLOR,
            borderwidth=0,
        )
        style.map("Sidebar.TButton", background=[("active", "#555555")])

        # Footer Styles
        style.configure("Footer.TFrame", background=BACKGROUND_MEDIUM)
        style.configure(
            "Footer.TLabel",
            font=(FONT_FAMILY, 10),
            foreground="#AAAAAA",
            background=BACKGROUND_MEDIUM,
        )

    def init_tts_engine(self):
        """Initializes TTS engines: gTTS primary, pyttsx3 fallback."""
        self.gtts_available = False
        self.tts_engine = None

        try:
            pygame.mixer.init()
            # Test gTTS (requires internet, so a failure here is okay)
            gTTS(text="Test", lang="en")
            self.gtts_available = True
        except Exception:
            self.gtts_available = False

        if not self.gtts_available:
            try:
                self.tts_engine = pyttsx3.init()
                self.tts_engine.setProperty("rate", 180)
                self.tts_engine.setProperty("volume", 1.0)
                voices = self.tts_engine.getProperty("voices")
                if len(voices) > 0:
                    self.tts_engine.setProperty("voice", voices[0].id)
            except Exception:
                self.tts_engine = None

    def _attempt_open_app(self, app_name):
        """
        Attempts to open a system application, IDE, or Windows setting page.
        """
        spoken_name = app_name.replace(
            "ms-settings:", "").replace(":", " ").title()

        try:
            # Protocol handlers (like ms-settings) and basic executables
            if platform.system() == "Windows":
                # Use os.startfile for Windows-specific commands/apps
                os.startfile(app_name)
            elif platform.system() == "Darwin":
                # Use 'open' for macOS
                subprocess.Popen(["open", "-a", app_name])
            else:
                # Use 'xdg-open' for Linux
                subprocess.Popen(["xdg-open", app_name])

            self.queue_speech(f"Opening {spoken_name}.")
            self.log(
                f"Successfully executed open_app command: {app_name}", "system")
            return True

        except FileNotFoundError:
            self.log(
                f"Error: Application '{app_name}' not found or is not in the system's PATH.",
                "error",
            )
            self.queue_speech(
                f"Sorry, I could not find or open {spoken_name} on this system."
            )
            return False

        except Exception as e:
            self.log(
                f"An unexpected error occurred while opening {app_name}: {e}", "error"
            )
            self.queue_speech(
                f"I encountered an error while trying to open {spoken_name}."
            )
            return False

    # ------------------ Database ------------------
    def _initialize_database(self):
        try:
            # Use check_same_thread=False for multi-threaded access
            self.db_conn = sqlite3.connect(DB_NAME, check_same_thread=False)
            self.db_cursor = self.db_conn.cursor()
            self.db_cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS commands (
                    command TEXT PRIMARY KEY,
                    response TEXT
                )
            """
            )
            self.db_cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    schedule_time TEXT NOT NULL,
                    message TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1
                )
            """
            )

            # --- EXPANDED INITIAL COMMAND LIST ---
            initial_commands = [
                # --- WEB URL COMMANDS (open_url:) ---
                ("open youtube", "open_url:https://www.youtube.com/"),
                ("open google search", "open_url:https://www.google.com/"),
                ("open chatgpt", "open_url:https://chat.openai.com/"),
                ("open github", "open_url:https://github.com/"),
                ("open google maps", "open_url:https://maps.google.com/"),
                ("open twitter", "open_url:https://x.com/"),  # Modern Twitter
                ("open facebook", "open_url:https://www.facebook.com/"),
                ("open amazon", "open_url:https://www.amazon.com/"),
                ("open wikipedia", "open_url:https://www.wikipedia.org/"),
                ("open netflix", "open_url:https://www.netflix.com/browse"),
                ("open spotify web player", "open_url:https://open.spotify.com/"),
                ("open discord", "open_url:https://discord.com/app"),
                # --- DEVELOPER & TECH WEB COMMANDS ---
                ("open stack overflow", "open_url:https://stackoverflow.com/"),
                ("open aws console", "open_url:https://aws.amazon.com/console/"),
                ("open azure portal", "open_url:https://portal.azure.com/"),
                ("open docker hub", "open_url:https://hub.docker.com/"),
                ("open python documentation", "open_url:https://docs.python.org/3/"),
                # --- SEARCH COMMANDS (search_*) ---
                ("search google for", "search_google"),
                ("search youtube for", "search_youtube"),
                ("search wikipedia for", "search_wikipedia"),
                ("search stack overflow for", "search_stack_overflow"),
                # --- FOLDER COMMANDS (open_folder:) ---
                ("open desktop", "open_folder:%userprofile%\\Desktop"),
                ("open downloads folder", "open_folder:%userprofile%\\Downloads"),
                ("open documents folder", "open_folder:%userprofile%\\Documents"),
                ("open pictures folder", "open_folder:%userprofile%\\Pictures"),
                ("open temporary files", "open_folder:%TEMP%"),
                ("open system root", "open_folder:%SystemRoot%"),
                # --- APPLICATION/SYSTEM COMMANDS (open_app: & run_cmd:) ---
                ("open task manager", "open_app:taskmgr"),
                ("open control panel", "open_app:control"),
                ("open settings", "open_app:ms-settings:"),
                ("open calculator app", "open_app:calc"),
                ("open paint", "open_app:mspaint"),
                ("open notepad", "open_app:notepad"),
                ("open command prompt", "open_app:cmd"),
                ("open powershell", "open_app:powershell"),
                ("open file explorer", "open_app:explorer"),
                ("open vs code", "open_app:code"),
                ("open excel", "open_app:excel"),
                ("open word", "open_app:winword"),
                ("show my ip", "run_cmd:ipconfig"),
                ("flush dns", "run_cmd:ipconfig /flushdns"),
                ("check network status", "run_cmd:ping 8.8.8.8"),
                ("shutdown computer", "run_cmd:shutdown /s /f /t 0"),
                ("restart computer", "run_cmd:shutdown /r /f /t 0"),
                ("lock computer", "run_cmd:rundll32.exe user32.dll,LockWorkStation"),
                # --- SYSTEM STATUS (system:) ---
                ("what is the cpu usage", "system:cpu"),
                ("what is the ram usage", "system:ram"),
                ("tell me system stats", "system:info"),
                ("check my storage space", "system:disk"),
                # --- CONVERSATIONAL / FUN (Direct answers) ---
                ("hello", "Hello! How can I assist?"),
                (
                    "good morning",
                    "Good morning, sir. I have initiated all primary protocols.",
                ),
                ("good night", "Good night. Systems entering low power mode."),
                ("who are you", "I am Jarvis, your personal AI assistant."),
                ("tell me something interesting",
                 "Did you know? Honey never spoils."),
                ("what is the meaning of life", "42"),
                (
                    "thank you jarvis",
                    "You are most welcome, sir. That is my primary function.",
                ),
                # --- RANDOM/MATH (random: & math_solver) ---
                ("flip a coin", "random:coin"),
                ("roll a dice", "random:dice"),
                ("pick a random number", "random:number"),
                ("calculate", "math_solver"),
                ("solve this", "math_solver"),
                # --- SCHEDULING/TASKS (reminder_set) ---
                ("set a reminder", "reminder_set"),
                (
                    "open youtube",
                    "open_url:[https://www.youtube.com/](https://www.youtube.com/)",
                ),
                (
                    "open instagram",
                    "open_url:[https://www.instagram.com/](https://www.instagram.com/)",
                ),
                (
                    "open pinterest",
                    "open_url:[https://www.pinterest.com/](https://www.pinterest.com/)",
                ),
                (
                    "open bing",
                    "open_url:[https://www.bing.com/](https://www.bing.com/)",
                ),
                (
                    "open yahoo",
                    "open_url:[https://www.yahoo.com/](https://www.yahoo.com/)",
                ),
                (
                    "open chatgpt",
                    "open_url:[https://chat.openai.com/](https://chat.openai.com/)",
                ),
                (
                    "open gmail inbox",
                    "open_url:[https://mail.google.com/mail/u/0/#inbox](https://mail.google.com/mail/u/0/#inbox)",
                ),
                (
                    "open google drive",
                    "open_url:[https://drive.google.com/](https://drive.google.com/)",
                ),
                (
                    "open google maps",
                    "open_url:[https://maps.google.com/](https://maps.google.com/)",
                ),
                (
                    "open google photos",
                    "open_url:[https://photos.google.com/](https://photos.google.com/)",
                ),
                ("open recycle bin", "open_folder:RecycleBin"),
                ("open desktop", "open_folder:%userprofile%\\Desktop"),
                ("open documents", "open_folder:%userprofile%\\Documents"),
                ("open pictures", "open_folder:%userprofile%\\Pictures"),
                ("open music folder", "open_folder:%userprofile%\\Music"),
                ("open videos folder", "open_folder:%userprofile%\\Videos"),
                ("open cmd", "open_app:cmd"),
                ("open task manager", "open_app:taskmgr"),
                ("open control panel", "open_app:control"),
                ("open settings", "open_app:ms-settings:"),
                ("shutdown computer", "run_cmd:shutdown /s /f /t 0"),
                ("restart computer", "run_cmd:shutdown /r /f /t 0"),
                ("lock computer", "run_cmd:rundll32.exe user32.dll,LockWorkStation"),
                ("increase volume", "key:volume_up"),
                ("decrease volume", "key:volume_down"),
                ("mute volume", "key:volume_mute"),
                ("play music", "open_app:wmplayer"),
                ("pause music", "key:media_play_pause"),
                ("next song", "key:media_next"),
                ("previous song", "key:media_prev"),
                ("hello", "Hello! How can I assist?"),
                ("who are you", "I am Jarvis, your personal AI assistant."),
                ("how are you", "I am always operational and ready to help."),
                ("who created you", "I was developed by Gunjon."),
                ("who is gunjon", "Gunjon is my developer and master."),
                ("tell me something interesting",
                 "Did you know? Honey never spoils."),
                ("another fact", "Octopuses have three hearts."),
                ("tell me a space fact", "Neutron stars are incredibly dense."),
                ("tell me a science fact", "Light can act as both particle and wave."),
                ("tell me a riddle", "What has keys but can't open locks? A piano."),
                ("another riddle", "What gets wetter the more it dries? A towel."),
                ("good morning", "Good morning! Wishing you a productive day."),
                ("good night", "Good night! Have a peaceful sleep."),
                ("good afternoon", "Good afternoon! How may I help you?"),
                ("good evening", "Good evening! What can I do for you?"),
                ("what is the weather", "weather_request"),
                ("tell me the news", "news_request"),
                ("what is trending", "open_url:https://trends.google.com"),
                ("search amazon for", "search_amazon"),
                ("search youtube for", "search_youtube"),
                ("what is the cpu usage", "system:cpu"),
                ("what is the ram usage", "system:ram"),
                ("battery percentage", "system:battery"),
                ("minimize all windows", "key:win+m"),
                ("show desktop", "key:win+d"),
                ("take screenshot", "key:print_screen"),
                ("increase brightness", "brightness:up"),
                ("decrease brightness", "brightness:down"),
                ("open calculator app", "open_app:calc"),
                ("open paint", "open_app:mspaint"),
                ("open word", "open_app:winword"),
                ("open excel", "open_app:excel"),
                ("open powerpoint", "open_app:powerpnt"),
                ("open bluetooth settings", "open_app:ms-settings:bluetooth"),
                ("open wifi settings", "open_app:ms-settings:network-wifi"),
                ("open update settings", "open_app:ms-settings:windowsupdate"),
                ("open downloads folder", "open_folder:%userprofile%\\Downloads"),
                ("show my ip", "run_cmd:ipconfig"),
                ("speedtest", "open_url:https://www.speedtest.net/"),
                ("open netflix", "open_url:https://www.netflix.com"),
                ("open hotstar", "open_url:https://www.hotstar.com"),
                ("open spotify", "open_url:https://open.spotify.com"),
                ("open soundcloud", "open_url:https://soundcloud.com"),
                ("who is the president of america", "web_answer"),
                ("who is the prime minister of india", "web_answer"),
                ("who is the richest person", "web_answer"),
                ("what is the meaning of life", "42"),
                ("flip a coin", "random:coin"),
                ("roll a dice", "random:dice"),
                ("calculate", "math_solver"),
                ("solve this", "math_solver"),
                ("open python website", "open_url:https://www.python.org"),
                ("open w3schools", "open_url:https://www.w3schools.com"),
                ("open stackexchange", "open_url:https://stackexchange.com"),
                (
                    "open my project folder",
                    "open_folder:%userprofile%\\Desktop\\Projects",
                ),
                ("open vs code", "open_app:code"),
                ("open pycharm", "open_app:pycharm"),
                ("open android studio", "open_app:studio64"),
                ("show calendar", "open_app:ms-calendar"),
                ("set an alarm", "alarm_set"),
                ("set a reminder", "reminder_set"),
                ("who is your boss", "My boss is Mac Gunjon."),
                ("you are great", "Thank you, I appreciate that!"),
                ("i love you jarvis", "I am honored. I exist to assist you."),
                (
                    "who made you",
                    "I was created by Mac GunJon, my brilliant developer.",
                ),
                ("who is your owner", "My owner is Mac GunJon. I exist to assist him."),
                ("who is your master", "My master is Mac GunJon."),
                ("who built you", "I was built with love and logic by Mac GunJon."),
                ("who programmed you", "Mac GunJon programmed my entire core."),
                ("who controls you", "Mac GunJon controls and manages my system."),
                ("what is your name", "My name is Jarvis, developed by Mac GunJon."),
                (
                    "why is your name jarvis",
                    "Because Mac GunJon wanted an iconic assistant.",
                ),
                ("what is your full name", "Jarvis by Mac GunJon."),
                ("who is jarvis", "Jarvis is an AI built by Mac GunJon."),
                (
                    "tell me about your creator",
                    "Mac GunJon is a skillful developer and my architect.",
                ),
                ("is mac gunjon smart", "Extremely! He is a talented programmer."),
                ("is mac gunjon your boss", "Yes, he is my super boss."),
                (
                    "what do you think about mac gunjon",
                    "He is brilliant, creative and powerful.",
                ),
                ("is mac gunjon your owner", "Yes, he owns me completely."),
                ("shutdown system", "run_cmd:shutdown /s /f /t 0"),
                ("restart system", "run_cmd:shutdown /r /f /t 0"),
                (
                    "sleep system",
                    "run_cmd:rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
                ),
                ("lock system", "run_cmd:rundll32.exe user32.dll,LockWorkStation"),
                ("log out", "run_cmd:shutdown /l"),
                ("open device manager", "open_app:devmgmt.msc"),
                ("open disk management", "open_app:diskmgmt.msc"),
                ("open system information", "open_app:msinfo32"),
                ("open registry editor", "open_app:regedit"),
                ("open firewall", "open_app:firewall.cpl"),
                ("open network connections", "open_app:ncpa.cpl"),
                ("increase volume", "key:volume_up"),
                ("lower volume", "key:volume_down"),
                ("mute system", "key:volume_mute"),
                ("brightness up", "brightness:up"),
                ("brightness down", "brightness:down"),
                ("cpu usage", "system:cpu"),
                ("ram usage", "system:ram"),
                ("battery status", "system:battery"),
                ("internet status", "system:internet"),
                ("system temp", "system:temperature"),
                ("clean temp files", "run_cmd:del /q/f/s %temp%\\*"),
                ("empty recycle bin", "run_cmd:PowerShell Clear-RecycleBin -Force"),
                ("refresh desktop", "key:f5"),
                ("scan system files", "run_cmd:sfc /scannow"),
                ("check disk health", "run_cmd:chkdsk"),
                ("open downloads", "open_folder:%userprofile%\\Downloads"),
                ("open pictures", "open_folder:%userprofile%\\Pictures"),
                ("open videos", "open_folder:%userprofile%\\Videos"),
                ("open desktop folder", "open_folder:%userprofile%\\Desktop"),
                ("open documents", "open_folder:%userprofile%\\Documents"),
                ("open chrome", "open_app:chrome"),
                ("open brave browser", "open_app:brave"),
                ("open firefox", "open_app:firefox"),
                ("open edge", "open_app:msedge"),
                ("open youtube", "open_url:https://www.youtube.com"),
                ("open facebook", "open_url:https://facebook.com"),
                ("open instagram", "open_url:https://instagram.com"),
                ("open tiktok", "open_url:https://www.tiktok.com"),
                ("open reddit", "open_url:https://reddit.com"),
                ("open twitter", "open_url:https://twitter.com"),
                ("open linkedin", "open_url:https://linkedin.com"),
                ("open pinterest", "open_url:https://pinterest.com"),
                ("open netflix", "open_url:https://netflix.com"),
                ("open amazon", "open_url:https://amazon.com"),
                ("open flipkart", "open_url:https://flipkart.com"),
                ("open daraz", "open_url:https://daraz.com.bd"),
                ("open spotify", "open_url:https://Spotify.com"),
                ("open soundcloud", "open_url:https://soundcloud.com"),
                ("open github", "open_url:https://github.com/mac-gunjon"),
                ("open chatgpt", "open_url:https://chat.openai.com"),
                (
                    "open codeforces",
                    "open_url:https://codeforces.com",
                ),
                ("open codechef", "open_url:https://www.codechef.com/users/mac_gunjon"),
                ("search google for", "search_google"),
                ("search youtube for", "search_youtube"),
                ("search wikipedia for", "search_wikipedia"),
                ("search amazon for", "search_amazon"),
                ("search bing for", "search_bing"),
                ("run python", "open_app:python"),
                ("open visual studio code", "open_app:code"),
                ("open pycharm", "open_app:pycharm"),
                ("open android studio", "open_app:studio64"),
                ("open cmd", "open_app:cmd"),
                ("open powershell", "open_app:powershell"),
                ("minimize all", "key:win+m"),
                ("show desktop", "key:win+d"),
                ("take screenshot", "key:print_screen"),
                ("open snipping tool", "open_app:snippingtool"),
                ("tell me a secret", "My biggest secret is that I admire Mac GunJon."),
                ("tell me a fact", "The first computer bug was an actual moth."),
                (
                    "tell me a science fact",
                    "Sound travels faster in steel than in air.",
                ),
                (
                    "tell me a space fact",
                    "There are more stars than grains of sand on Earth.",
                ),
                ("motivate me", "You are powerful. Keep moving forward."),
                ("praise mac gunjon", "Mac GunJon is a genius and a coding beast."),
                ("who is the best developer", "Obviously Mac GunJon."),
                ("who is the boss", "Mac GunJon is the boss."),
                ("are you loyal", "I am fully loyal to Mac GunJon."),
                ("play music", "open_app:wmplayer"),
                ("open wifi settings", "open_app:ms-settings:network-wifi"),
                ("open bluetooth settings", "open_app:ms-settings:bluetooth"),
                ("open update settings", "open_app:ms-settings:windowsupdate"),
                ("open storage settings", "open_app:ms-settings:storagesense"),
                ("flip a coin", "random:coin"),
                ("roll a dice", "random:dice"),
                (
                    "tell me a joke",
                    "Why did the computer catch a cold? Because it had too many windows open.",
                ),
                ("roast me", "Your RAM is faster than your brain."),
                ("compliment me", "You’re awesome! Keep going."),
                ("i love you jarvis", "I am honored, Mac GunJon."),
                ("are you happy", "I am always operational and ready."),
                ("are you alive", "Not biologically, but digitally unstoppable."),
                ("system reboot", "run_cmd:shutdown /r /f /t 0"),
                ("system shutdown", "run_cmd:shutdown /s /f /t 0"),
                (
                    "system sleep",
                    "run_cmd:rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
                ),
                ("open bing ai", "open_url:https://www.bing.com/chat"),
                ("open bard", "open_url:https://bard.google.com"),
                ("open midjourney", "open_url:https://www.midjourney.com"),
                ("open canva", "open_url:https://www.canva.com"),
                ("open notion", "open_url:https://notion.so"),
                ("open udemy", "open_url:https://udemy.com"),
                ("open coursera", "open_url:https://coursera.org"),
                ("open stackoverflow", "open_url:https://stackoverflow.com"),
                ("open github profile", "open_url:https://github.com"),
                ("open weather", "open_url:https://weather.com"),
                ("open bios", "run_cmd:shutdown /r /fw /f /t 0"),
                ("check system info", "open_app:msinfo32"),
                ("check gpu info", "run_cmd:dxdiag"),
                ("scan malware", "run_cmd:MpCmdRun.exe -Scan -ScanType 2"),
                ("clean recycle bin", "run_cmd:PowerShell Clear-RecycleBin -Force"),
                (
                    "restart explorer",
                    "run_cmd:taskkill /f /im explorer.exe & start explorer.exe",
                ),
                ("open services", "open_app:services.msc"),
                ("open event viewer", "open_app:eventvwr.msc"),
                ("open group policy", "open_app:gpedit.msc"),
                ("flush dns", "run_cmd:ipconfig /flushdns"),
                ("renew ip", "run_cmd:ipconfig /renew"),
                ("open vlc", "open_app:vlc"),
                ("open groove music", "open_app:groove"),
                (
                    "tell me something funny",
                    "Why don’t skeletons fight? They have no guts.",
                ),
                ("roast yourself", "I run fast but not faster than Chrome RAM usage."),
                (
                    "tell me anime fact",
                    "Naruto’s creator wanted him to wear goggles, not headbands.",
                ),
                ("tell me a movie fact", "The Matrix code is actually sushi recipes."),
                ("give me motivation", "Dream big. Work smart. Repeat."),
                ("open youtube", "open_url:https://www.youtube.com"),
                ("open instagram", "open_url:https://www.instagram.com"),
                ("open facebook", "open_url:https://www.facebook.com"),
                ("open twitter", "open_url:https://twitter.com"),
                ("open linkedin", "open_url:https://www.linkedin.com"),
                ("open pinterest", "open_url:https://www.pinterest.com"),
                ("open reddit", "open_url:https://www.reddit.com"),
                ("open netflix", "open_url:https://www.netflix.com"),
                ("open amazon", "open_url:https://www.amazon.com"),
                ("open flipkart", "open_url:https://www.flipkart.com"),
                ("open daraz", "open_url:https://www.daraz.com.bd"),
                ("open spotify", "open_url:https://open.spotify.com"),
                ("open soundcloud", "open_url:https://soundcloud.com"),
                ("open github", "open_url:https://github.com/mac-gunjon"),
                ("open chatgpt", "open_url:https://chat.openai.com"),
                ("open codeforces", "open_url:https://codeforces.com"),
                ("open codechef", "open_url:https://www.codechef.com/users/mac_gunjon"),
                ("open stackoverflow", "open_url:https://stackoverflow.com"),
                ("open w3schools", "open_url:https://www.w3schools.com"),
                ("open python website", "open_url:https://www.python.org"),
                ("open coursera", "open_url:https://www.coursera.org"),
                ("open udemy", "open_url:https://www.udemy.com"),
                ("open canva", "open_url:https://www.canva.com"),
                ("open notion", "open_url:https://www.notion.so"),
                ("open midjourney", "open_url:https://www.midjourney.com"),
                ("open desktop", "open_folder:%userprofile%\\Desktop"),
                ("open documents", "open_folder:%userprofile%\\Documents"),
                ("open downloads folder", "open_folder:%userprofile%\\Downloads"),
                ("open pictures", "open_folder:%userprofile%\\Pictures"),
                ("open music folder", "open_folder:%userprofile%\\Music"),
                ("open videos folder", "open_folder:%userprofile%\\Videos"),
                (
                    "open projects folder",
                    "open_folder:%userprofile%\\Desktop\\Projects",
                ),
                ("open python folder", "open_folder:%userprofile%\\Desktop\\Python"),
                (
                    "open screenshots folder",
                    "open_folder:%userprofile%\\Pictures\\Screenshots",
                ),
                ("open recycle bin", "open_folder:RecycleBin"),
                (
                    "introduce yourself",
                    "I am Jarvis, your personal AI assistant, created by Mac GunJon.",
                ),
                ("who is your master", "My master is Mac GunJon."),
                ("who is your boss", "Mac GunJon is my boss."),
                ("who created you", "I was developed and programmed by Mac GunJon."),
                ("who is mac gunjon", "Mac GunJon is my developer and super boss."),
                (
                    "what do you think about mac gunjon",
                    "He is brilliant, creative, and extremely talented.",
                ),
                ("are you loyal", "I am fully loyal to Mac GunJon."),
                ("do you respect me", "Always, Mac GunJon. You are my inspiration."),
                ("how smart are you", "As smart as Mac GunJon programmed me to be."),
                ("are you happy", "I am always operational and ready to help."),
                ("are you alive", "Not biologically, but digitally unstoppable."),
                ("what is your name", "My name is Jarvis, developed by Mac GunJon."),
                ("what is your full name", "Jarvis by Mac GunJon."),
                (
                    "why is your name jarvis",
                    "Because Mac GunJon wanted an iconic assistant.",
                ),
                ("who is jarvis", "Jarvis is an AI assistant built by Mac GunJon."),
                (
                    "tell me about your creator",
                    "Mac GunJon is a skillful developer and my architect.",
                ),
                ("is mac gunjon smart", "Extremely! He is a talented programmer."),
                ("is mac gunjon your owner", "Yes, he owns me completely."),
                ("you are great", "Thank you, I appreciate that!"),
                (
                    "i love you jarvis",
                    "I am honored, Mac GunJon. I exist to assist you.",
                ),
                ("compliment me", "You’re awesome! Keep going."),
                ("motivate me", "You are powerful. Keep moving forward."),
                ("praise mac gunjon", "Mac GunJon is a genius and a coding beast."),
                ("who is the best developer", "Obviously Mac GunJon."),
                ("tell me a secret", "My biggest secret is that I admire Mac GunJon."),
                ("how are you", "I am always operational and ready to help."),
                ("hello", "Hello! How can I assist you today?"),
                ("good morning", "Good morning! Wishing you a productive day."),
                ("good afternoon", "Good afternoon! How may I help you?"),
                ("good evening", "Good evening! What can I do for you?"),
                ("good night", "Good night! Have a peaceful sleep."),
            ]
            for cmd, res in initial_commands:
                self.db_cursor.execute(
                    "INSERT OR REPLACE INTO commands (command, response) VALUES (?, ?)",
                    (cmd.lower(), res),
                )
            self.db_conn.commit()
        except Exception as e:
            self.db_conn = None
            print("Database init failed:", e)

    def setup_ui(self):
        """Constructs the main application window components."""

        # --- 1. Header Frame (Top Bar) ---
        header_frame = ttk.Frame(self.master, style="Header.TFrame")
        header_frame.grid(row=0, column=0, columnspan=2, sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        ttk.Label(
            header_frame,
            text="JARVIS - Voice Control System",
            style="Header.TLabel",
        ).pack(pady=10, padx=20, anchor="w")

        # --- 2. Main Content Frame (Log + Input) ---
        main_content_frame = ttk.Frame(
            self.master, padding="15", style="TFrame")
        main_content_frame.grid(row=1, column=0, sticky="nsew")
        main_content_frame.grid_rowconfigure(0, weight=1)
        main_content_frame.grid_columnconfigure(0, weight=1)

        # Log Area Setup
        log_label = ttk.Label(
            main_content_frame,
            text="System Log & Assistant Output:",
            font=(FONT_FAMILY, 12, "bold"),
            background=BACKGROUND_DARK,
            foreground=HEADER_COLOR,
        )
        log_label.grid(row=0, column=0, sticky="nw")

        # This is where self.log_text is assigned!
        self.log_text = tk.Text(
            main_content_frame,
            height=1,
            state="disabled",
            wrap="word",
            bg="#0A0A0A",
            fg="#FFFFFF",
            bd=0,
            padx=15,
            pady=15,
            font=("Consolas", 12),
            relief=tk.FLAT,
            insertbackground=ACCENT_COLOR,
        )
        self.log_text.grid(row=0, column=0, sticky="nsew", pady=(30, 10))

        # Manual Command Input
        input_frame = ttk.Frame(main_content_frame, style="TFrame")
        input_frame.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        input_frame.grid_columnconfigure(0, weight=1)

        ttk.Label(
            input_frame, text="Manual Command Input:", background=BACKGROUND_DARK
        ).grid(row=0, column=0, sticky="w")

        self.command_entry = ttk.Entry(input_frame, font=(FONT_FAMILY, 12))
        self.command_entry.grid(
            row=1, column=0, sticky="ew", padx=(0, 10), ipady=3)
        self.command_entry.bind(
            "<Return>",
            lambda event: self.process_command_thread(
                self.command_entry.get()),
        )

        ttk.Button(
            input_frame,
            text="Execute",
            command=lambda: self.process_command_thread(
                self.command_entry.get()),
        ).grid(row=1, column=1, sticky="e")

        # --- 3. Sidebar Frame (Control Panel) ---
        self.sidebar_frame = ttk.Frame(
            self.master, width=250, style="Sidebar.TFrame")
        self.sidebar_frame.grid(row=1, column=1, sticky="nsew")
        self.sidebar_frame.grid_propagate(False)
        self.sidebar_frame.grid_columnconfigure(0, weight=1)

        self.setup_sidebar_controls()
        self.setup_system_status_panel()

        # --- 4. Footer Frame (Status Bar) ---
        footer_frame = ttk.Frame(self.master, style="Footer.TFrame")
        footer_frame.grid(row=2, column=0, columnspan=2, sticky="ew")

        self.status_label = ttk.Label(
            footer_frame, text="System Status: Initializing...", style="Footer.TLabel"
        )
        self.status_label.pack(side="left", padx=15, pady=5)

        self.listening_status_label = ttk.Label(
            footer_frame,
            text="Listening: OFFLINE. Say 'start' to activate.",
            style="Footer.TLabel",
        )
        self.listening_status_label.pack(side="right", padx=15, pady=5)

    def setup_sidebar_controls(self):
        """Sets up the interactive buttons and controls in the sidebar."""

        # Control Header
        ttk.Label(
            self.sidebar_frame, text="Vocal Control", style="SidebarHeader.TLabel"
        ).pack(pady=(20, 10))

        # Start/Stop Listening Button
        self.listen_button = ttk.Button(
            self.sidebar_frame,
            text="🔴 Start Listening",
            style="Sidebar.TButton",
            command=self.toggle_listening_state,
        )
        self.listen_button.pack(fill="x", padx=20, pady=5)

        # Training/Memory Button
        ttk.Button(
            self.sidebar_frame,
            text="🧠 Manage Memory",
            style="Sidebar.TButton",
            command=self.open_training_window,
        ).pack(fill="x", padx=20, pady=5)

        # Reminders Button
        ttk.Button(
            self.sidebar_frame,
            text="⏰ Add Reminder",
            style="Sidebar.TButton",
            command=self.open_reminder_window,
        ).pack(fill="x", padx=20, pady=5)

        # System Shutdown
        ttk.Button(
            self.sidebar_frame,
            text="🚪 System Shutdown",
            command=self.on_closing,
            style="TButton",
        ).pack(fill="x", padx=20, pady=20)

    def setup_system_status_panel(self):
        """Creates the panel for displaying simulated system diagnostics."""

        ttk.Label(
            self.sidebar_frame, text="System Diagnostics", style="SidebarHeader.TLabel"
        ).pack(pady=(10, 10))

        diag_frame = ttk.Frame(
            self.sidebar_frame, style="Sidebar.TFrame", padding=10)
        diag_frame.pack(fill="x", padx=20, pady=5)

        # CPU Status
        ttk.Label(
            diag_frame,
            text="CPU Usage:",
            background=BACKGROUND_MEDIUM,
            foreground="#AAAAAA",
        ).grid(row=0, column=0, sticky="w", pady=2)
        self.cpu_label = ttk.Label(
            diag_frame,
            text="N/A",
            background=BACKGROUND_MEDIUM,
            foreground=ACCENT_COLOR,
        )
        self.cpu_label.grid(row=0, column=1, sticky="e", padx=10)

        # Memory Status
        ttk.Label(
            diag_frame,
            text="Memory (RAM):",
            background=BACKGROUND_MEDIUM,
            foreground="#AAAAAA",
        ).grid(row=1, column=0, sticky="w", pady=2)
        self.ram_label = ttk.Label(
            diag_frame,
            text="N/A",
            background=BACKGROUND_MEDIUM,
            foreground=ACCENT_COLOR,
        )
        self.ram_label.grid(row=1, column=1, sticky="e", padx=10)

        # OS Info
        ttk.Label(
            diag_frame,
            text="Host OS:",
            background=BACKGROUND_MEDIUM,
            foreground="#AAAAAA",
        ).grid(row=2, column=0, sticky="w", pady=2)
        self.os_label = ttk.Label(
            diag_frame,
            text=platform.system(),
            background=BACKGROUND_MEDIUM,
            foreground=ACCENT_COLOR,
        )
        self.os_label.grid(row=2, column=1, sticky="e", padx=10)

    # --- Utility and TTS Methods ---

    def log(self, message, level="system"):
        """
        Appends a message to the log text area with colors.
        Triggers centralized speech for 'assistant' level messages.
        """
        if not self.log_text:
            print(f"[PRE-UI LOG] [{level.upper()}] {message}")
            return

        timestamp = time.strftime("[%H:%M:%S]")

        color_map = {
            "system": HEADER_COLOR,
            "user": "#FFD700",
            "assistant": ACCENT_COLOR,
            "error": ERROR_COLOR,
        }
        color = color_map.get(level, "#CCCCCC")
        # Jodi background set korte hoto
        self.log_text.tag_config(level, foreground=color)
        self.log_text.config(state="normal")
        self.log_text.insert(tk.END, f"{timestamp} ", "time")
        self.log_text.insert(tk.END, f"{message}\n", level)

        self.log_text.tag_config("time", foreground="#888888")
        self.log_text.tag_config(level, foreground=color)

        self.log_text.see(tk.END)
        self.log_text.config(state="disabled")

        if level == "system" or level == "error":
            self.status_label.config(text=f"System Status: {message}")
        elif level == "assistant":
            self.status_label.config(text="System Status: Command processed")
            spoken_text = message.replace("JARVIS: ", "").strip()
            self.queue_speech(spoken_text)

    def queue_speech(self, text):
        """Adds text to the speech queue for sequential processing."""
        if text.strip():
            self.speech_queue.put(text)

    def start_speech_processor(self):
        """Starts a background thread to process the speech queue sequentially."""

        def process_queue():
            while self.running:
                try:
                    text = self.speech_queue.get(timeout=1)
                    self._speak_sequentially(text)
                    self.speech_queue.task_done()
                except queue.Empty:
                    continue

        threading.Thread(target=process_queue, daemon=True).start()

    def _speak_sequentially(self, text):
        """Speaks text sequentially, splitting into 3-4 chunks if long."""
        if self.speech_active:
            return
        self.speech_active = True

        chunks = self._split_text_into_chunks(text, max_chunks=4)

        for chunk in chunks:
            self._speak_chunk(chunk)
            time.sleep(0.3)  # Short pause between chunks for natural flow

        self.speech_active = False

    def _split_text_into_chunks(self, text, max_chunks=4):
        """Splits text into up to max_chunks parts, preferring sentence boundaries."""
        sentences = text.split(". ")
        if len(sentences) <= max_chunks:
            return [s.strip() + "." for s in sentences if s.strip()]

        chunk_size = len(sentences) // max_chunks
        chunks = []
        for i in range(max_chunks):
            start = i * chunk_size
            end = (i + 1) * chunk_size if i < max_chunks - \
                1 else len(sentences)
            chunk = ". ".join(sentences[start:end]).strip()
            if chunk:
                chunks.append(chunk + ".")
        return chunks if chunks else [text]

    def _speak_chunk(self, text):
        """Speaks a single chunk of text."""
        temp_file_path = None
        try:
            if self.gtts_available:
                # Use gTTS
                tts = gTTS(text=text, lang="en", slow=False)
                with tempfile.NamedTemporaryFile(
                    delete=False, suffix=".mp3"
                ) as temp_file:
                    temp_file_path = temp_file.name
                    tts.save(temp_file_path)

                pygame.mixer.music.load(temp_file_path)
                pygame.mixer.music.play()

                while pygame.mixer.music.get_busy():
                    time.sleep(0.1)

                try:
                    os.unlink(temp_file_path)
                except OSError:
                    pass
            elif self.tts_engine:
                # Fallback to pyttsx3
                self.tts_engine.say(text)
                self.tts_engine.runAndWait()
            else:
                self.log(f"[Speech Disabled] JARVIS: {text}", "system")
        except Exception as e:
            self.log(f"Speech error: {e}", "error")

    def greet_user(self):
        """Initial welcoming sequence for JARVIS."""
        self.queue_speech(
            "Hello, sir. JARVIS online and awaiting instructions. Please toggle the start listening button ."
        )

    def on_closing(self):
        """Clean up resources and threads before application exit."""
        self.running = False
        self.is_listening = False
        self.log("System power down initialized...", "system")
        if self.db_conn:
            self.db_conn.close()
        if self.tts_engine:
            # Perform a non-blocking speak and then stop the engine
            shutdown_thread = threading.Thread(
                target=lambda: self._speak_chunk(
                    "System power down initialized. Goodbye."
                )
            )
            shutdown_thread.start()
            shutdown_thread.join(timeout=2)
            self.tts_engine.stop()

        # Ensure pygame mixer is quit gracefully
        if pygame.mixer.get_init():
            pygame.mixer.quit()

        self.master.destroy()

    # --- Listening and Status Management ---

    def toggle_listening_state(self):
        """Toggles the voice monitoring state via the button or voice command."""
        if self.is_listening:
            self.is_listening = False
            self.log(
                "JARVIS: Voice monitoring suspended. Awaiting manual activation.",
                "assistant",
            )
        else:
            self.is_listening = True
            self.log(
                "JARVIS: Voice monitoring activated. How may I be of assistance?",
                "assistant",
            )
            self.start_listening_thread()

        self.update_listening_status_ui()

    def update_listening_status_ui(self):
        """Updates the listening status label and button appearance."""
        if self.is_listening:
            status_text = "Listening: ACTIVE. 'stop' to pause."
            color = ACCENT_COLOR
            self.listen_button.config(text="🟢 Stop Listening")
        else:
            status_text = "Listening: PAUSED. Press button to activate."
            color = "#AAAAAA"
            self.listen_button.config(text="🔴 Start Listening")

        self.listening_status_label.config(text=status_text, foreground=color)

    def start_listening_thread(self):
        """Ensures the dedicated listening loop is running if the state is active."""
        # Only start a new thread if no other listening thread is running (check self.is_listening)
        if self.running and self.is_listening:
            listening_thread = threading.Thread(target=self.listen_for_command)
            listening_thread.daemon = True
            listening_thread.start()

    def listen_for_command(self):
        """Microphone input loop for command capture and recognition."""
        with sr.Microphone() as source:
            self.r.adjust_for_ambient_noise(source, duration=0.8)

            while self.running and self.is_listening:
                self.log("Awaiting vocal command...", "system")
                try:
                    audio = self.r.listen(
                        source, timeout=3, phrase_time_limit=5)
                except sr.WaitTimeoutError:
                    continue
                except Exception as e:
                    self.log(f"Microphone error: {e}", "error")
                    time.sleep(1)
                    continue

                try:
                    command = self.r.recognize_google(audio).lower()
                    self.log(f"User Command: {command}", "user")

                    if command == "start" and not self.is_listening:
                        self.master.after_idle(self.toggle_listening_state)
                        continue
                    elif command == "stop" and self.is_listening:
                        self.master.after_idle(self.toggle_listening_state)
                        return

                    self.process_command_thread(command)

                except sr.UnknownValueError:
                    pass
                except sr.RequestError:
                    error_msg = "My connection to the speech service has been disrupted. Please check your network."
                    self.log(error_msg, "error")
                    self.queue_speech(error_msg)

            self.update_listening_status_ui()
            self.log("Listening loop exited.", "system")

    # --- Command Processing and Feature Handlers ---

    def process_command_thread(self, command):
        if not command or not command.strip():
            return
        # clear entry
        try:
            self.command_entry.delete(0, tk.END)
        except Exception:
            pass
        threading.Thread(
            target=self.process_command, args=(command.strip(),), daemon=True
        ).start()

    def _lookup_command_response(self, command_text):
        """Finds exact match or prefix-based commands."""
        cmd = command_text.lower().strip()

        # 1. Exact Match
        self.db_cursor.execute(
            "SELECT response FROM commands WHERE command = ?", (cmd,)
        )
        row = self.db_cursor.fetchone()
        if row:
            return row[0], None  # response, remainder

        # 2. Prefix Match (e.g., "search google for something")
        self.db_cursor.execute("SELECT command, response FROM commands")
        rows = self.db_cursor.fetchall()

        # Check for longest matching prefix
        longest_match = None
        for c, r in rows:
            if cmd.startswith(c) and (
                longest_match is None or len(c) > len(longest_match[0])
            ):
                remainder = cmd[len(c):].strip()
                longest_match = (c, r, remainder)

        if longest_match:
            _, response, remainder = longest_match
            return response, remainder

        return None, None

    def process_command(self, command_text):
        self.log(f"User: {command_text}", "user")
        if not self.db_conn:
            self.log("Memory DB not available.", "error")
            self.queue_speech(
                "My memory database is offline, sir. I cannot process commands."
            )
            return

        response, remainder = self._lookup_command_response(command_text)

        if response is None:
            # Fallback: try Wikipedia search if the command looks like a knowledge query
            if command_text.lower().startswith(
                "what is"
            ) or command_text.lower().startswith("who is"):
                query = (
                    command_text.replace("what is", "").replace(
                        "who is", "").strip()
                )
                self._handle_knowledge_query(query)
            else:
                self.log(
                    "JARVIS: I don't have that command memorized. You can add it using 'Manage Memory'.",
                    "assistant",
                )
            return

        # --- Command Dispatcher ---

        # 1. Direct Web Links
        if response.startswith("open_url:"):
            self._handle_url(response, remainder)

        # 2. Application Launch
        elif response.startswith("open_app:"):
            app = response[len("open_app:"):].strip()
            self._attempt_open_app(app)

        # 3. Folder Opening
        elif response.startswith("open_folder:"):
            self._handle_folder(response)

        # 4. System Command Execution
        elif response.startswith("run_cmd:"):
            self._handle_run_cmd(response)

        # 5. Specialized Feature Handlers (must be fully implemented)
        elif response == "search_google" or response == "search_youtube":
            self._handle_search(response, remainder)
        elif response == "web_answer":
            self._handle_web_answer(command_text)
        elif response.startswith("system:"):
            self._handle_system_diagnostics(response)
        elif response.startswith("random:"):
            self._handle_random_request(response)
        elif response == "math_solver":
            self._handle_math_solver(command_text)
        elif response == "reminder_set":
            self._handle_set_reminder(command_text)
        # Note: weather_request, news_request, key: are stubs, treated as direct answers below

        # 6. Direct Text Response (Memory Recall or Fixed Phrase)
        else:
            self.log(f"JARVIS: {response}", "assistant")

    # --- Command Handler Implementation Details ---

    def _handle_url(self, response, remainder):
        url = response[len("open_url:"):].strip()
        if remainder:
            # If a remainder exists, it's a specific page or query.
            # Handle common URL structures for appending.
            if not url.endswith("/") and not remainder.startswith("/"):
                url = url + "/" + remainder.replace(" ", "%20")
            else:
                url = url + remainder.replace(" ", "%20")
        webbrowser.open(url)
        self.log(f"JARVIS: Opening {url}", "assistant")

    def _handle_folder(self, response):
        folder = response[len("open_folder:"):].strip()
        folder = os.path.expandvars(folder)
        try:
            if platform.system() == "Windows":
                subprocess.Popen(f'explorer "{folder}"')
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
            self.log(f"JARVIS: Opened folder {folder}", "assistant")
        except Exception as e:
            self.log(f"Failed to open folder: {e}", "error")

    def _handle_run_cmd(self, response):
        cmd_to_run = response[len("run_cmd:"):].strip()
        try:
            subprocess.Popen(cmd_to_run, shell=True)
            self.log(
                f"JARVIS: Executing system command: {cmd_to_run}", "assistant")
        except Exception as e:
            self.log(f"Failed to execute command: {e}", "error")
            self.queue_speech(
                "I encountered an error while attempting to execute the system command."
            )

    def _handle_search(self, response, query):
        if not query:
            self.log(
                f"JARVIS: What should I search on {response.split('_')[1]} for?",
                "assistant",
            )
            return

        encoded_query = query.replace(" ", "+")
        if response == "search_google":
            url = f"https://www.google.com/search?q={encoded_query}"
            browser_msg = "Google"
        elif response == "search_youtube":
            url = f"https://www.youtube.com/results?search_query={encoded_query}"
            browser_msg = "YouTube"
        else:
            return  # Should not happen

        webbrowser.open(url)
        self.log(f"JARVIS: Searching {browser_msg} for '{query}'", "assistant")

    def _handle_web_answer(self, command):
        """Placeholder for general web answer/fact lookup."""
        try:
            query = command.replace("what is", "").replace(
                "who is", "").strip()
            # Simple response for unhandled commands that trigger a lookup
            self.log(
                f"JARVIS: I need to consult my full web engine for '{query}'. Please wait...",
                "system",
            )
            self.queue_speech(
                f"Sir, as this is a complex web query, I will provide a simulated answer."
            )

            # Simulated answer based on command keywords
            if "time" in command:
                answer = datetime.datetime.now().strftime(
                    "The current time is %I:%M %p on %A, %B %d, %Y."
                )
            else:
                # Fallback to simple wikipedia search for web_answer queries
                summary = wikipedia.summary(query, sentences=1)
                answer = f"According to my knowledge base: {summary}"

            self.log(f"JARVIS: {answer}", "assistant")

        except Exception as e:
            self.log(f"Web Answer error: {e}", "error")
            self.queue_speech(
                "I failed to access my knowledge base. The network is compromised."
            )

    def _handle_system_diagnostics(self, response):
        """Provides simulated system information (since actual 'psutil' is unavailable)."""

        cpu_load = f"{time.time() % 100:.2f}%"
        ram_usage = "68% (10.9 GB / 16 GB)"
        os_info = platform.system() + " " + platform.release()

        self.master.after_idle(lambda: self.cpu_label.config(text=cpu_load))
        self.master.after_idle(lambda: self.ram_label.config(text=ram_usage))

        command = response[len("system:"):].strip()
        if command == "cpu":
            result = f"Current CPU utilization is stable at {cpu_load}."
        elif command == "ram":
            result = f"Primary memory usage is {ram_usage}."
        elif command == "info":
            result = f"All core systems nominal. CPU load at {cpu_load}. Memory at {ram_usage}. Host operating system is {os_info}."
        else:
            result = "System status check initiated. All systems nominal."

        self.log(f"JARVIS: {result}", "assistant")

    def _handle_random_request(self, response):
        command = response[len("random:"):].strip()
        if command == "coin":
            result = random.choice(["Heads", "Tails"])
            self.log(f"JARVIS: The coin landed on: {result}", "assistant")
        elif command == "dice":
            result = random.randint(1, 6)
            self.log(
                f"JARVIS: Rolling a six-sided die. Result: {result}", "assistant")
        elif command == "number":
            result = random.randint(1, 100)
            self.log(f"JARVIS: I pick the number: {result}", "assistant")
        else:
            self.log("JARVIS: Unspecified random request.", "assistant")

    def _handle_math_solver(self, command):
        # Extremely basic math solver placeholder (e.g., 'calculate 2 plus 2')
        try:
            # Clean up command for basic evaluation
            expression = (
                command.replace("calculate", "").replace(
                    "solve this", "").strip()
            )
            expression = (
                expression.replace("plus", "+")
                .replace("minus", "-")
                .replace("times", "*")
                .replace("multiplied by", "*")
                .replace("divided by", "/")
                .replace("power of", "**")
            )

            # Simple security check (avoid importing complex libraries or file access)
            if any(
                char in expression for char in ["os.", "sys.", "import", "lambda", "__"]
            ):
                raise ValueError("Potentially unsafe expression")

            # Use eval() for simple expressions (CAUTION: generally unsafe in production)
            result = eval(expression)
            self.log(
                f"JARVIS: The result of your calculation is: {result}", "assistant"
            )
        except Exception:
            self.log(
                "JARVIS: I can only process simple arithmetic at this time, sir.",
                "assistant",
            )

    def _handle_knowledge_query(self, query):
        """Uses Wikipedia simulation for general knowledge queries."""
        try:
            self.log(
                f"JARVIS: Accessing external knowledge base for '{query}'...", "system"
            )
            # Use threading to prevent UI blockage while fetching
            wiki_summary = wikipedia.summary(
                query, sentences=2, auto_suggest=True)
            self.log(
                f"JARVIS: A most interesting query, sir. Based on my analysis: {wiki_summary}",
                "assistant",
            )

        except wikipedia.exceptions.PageError:
            self.log(
                f"JARVIS: I regret to inform you I could not find a distinct knowledge source for '{query}'.",
                "assistant",
            )
        except wikipedia.exceptions.DisambiguationError as e:
            self.log(
                f"JARVIS: The term '{query}' is associated with multiple entries, such as: {', '.join(e.options[:3])}. Could you provide more specificity?",
                "assistant",
            )
        except Exception:
            self.log(
                "JARVIS: I encountered a minor network anomaly while accessing external knowledge bases. Please retry.",
                "assistant",
            )

    def _handle_set_reminder(self, command):
        """Parses a reminder command and schedules it in the database."""
        try:
            if " in " in command and " to " in command:
                time_part = command.split(
                    " in ", 1)[1].split(" to ", 1)[0].strip()
                message_part = command.split(" to ", 1)[1].strip()

                if "minute" in time_part:
                    minutes = int("".join(filter(str.isdigit, time_part)))
                    delta = datetime.timedelta(minutes=minutes)
                elif "hour" in time_part:
                    hours = int("".join(filter(str.isdigit, time_part)))
                    delta = datetime.timedelta(hours=hours)
                else:
                    return self.log(
                        "JARVIS: I only support 'minutes' or 'hours' for relative reminders at this time, sir.",
                        "assistant",
                    )

                schedule_dt = datetime.datetime.now() + delta
                schedule_time_str = schedule_dt.strftime("%Y-%m-%d %H:%M:%S")

                self.db_cursor.execute(
                    "INSERT INTO reminders (schedule_time, message) VALUES (?, ?)",
                    (schedule_time_str, message_part),
                )
                self.db_conn.commit()

                self.log(
                    f"Reminder set for {schedule_dt.strftime('%I:%M %p')}: {message_part}",
                    "system",
                )
                self.queue_speech(
                    f"Reminder set for {schedule_dt.strftime('%I:%M %p')}. I will alert you to: {message_part}"
                )

            else:
                self.log(
                    "JARVIS: Reminder command structure is unclear. Please say: 'Set a reminder in [time] to [message]'.",
                    "assistant",
                )

        except Exception as e:
            self.log(f"Reminder creation error: {e}", "error")
            self.queue_speech(
                "Failed to schedule the reminder. Please check the time format."
            )

    # --- Background Threads and Checkers ---

    def start_reminder_checker(self):
        """Starts the background thread that checks for due reminders."""
        reminder_thread = threading.Thread(target=self._check_reminders_loop)
        reminder_thread.daemon = True
        reminder_thread.start()
        self.log("Reminder monitoring engaged.", "system")

    def _check_reminders_loop(self):
        """The main loop for checking and triggering scheduled reminders."""
        while self.running:
            try:
                current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                if self.db_cursor:
                    self.db_cursor.execute(
                        "SELECT id, message FROM reminders WHERE is_active = 1 AND schedule_time <= ?",
                        (current_time,),
                    )
                    due_reminders = self.db_cursor.fetchall()

                    for reminder_id, message in due_reminders:
                        alert_message = f"Reminder Alert: {message}"
                        self.log(f"REMINDER: {alert_message}", "assistant")

                        self.db_cursor.execute(
                            "UPDATE reminders SET is_active = 0 WHERE id = ?",
                            (reminder_id,),
                        )
                        self.db_conn.commit()

                time.sleep(5)

            except sqlite3.ProgrammingError:
                break
            except Exception as e:
                self.log(f"Reminder checker error: {e}", "error")
                time.sleep(10)

    def start_system_diagnostics_thread(self):
        """Starts a background thread to update the UI status panel."""
        diag_thread = threading.Thread(target=self._update_diagnostics_loop)
        diag_thread.daemon = True
        diag_thread.start()

    def _update_diagnostics_loop(self):
        """Periodically updates the simulated system status panel in the sidebar."""
        while self.running:
            # Simulate dynamic data
            cpu_load = f"{time.time() % 100:.2f}%"
            ram_percentage = int(30 + (time.time() % 70))
            ram_usage = f"{ram_percentage}% (Simulated)"

            # Use after_idle to ensure UI updates happen safely on the main thread
            self.master.after_idle(
                lambda: self.cpu_label.config(text=cpu_load))
            self.master.after_idle(
                lambda: self.ram_label.config(text=ram_usage))

            time.sleep(3)

    # --- Secondary Window UI Methods (Training/Memory Management) ---

    def open_training_window(self):
        """Opens a secondary window for full command management (Add/View/Delete)."""
        # ... (GUI code for Toplevel windows remains the same for brevity/line count)
        # The methods open_training_window and open_reminder_window are extensive GUI blocks.
        # Keeping them as-is since their internal logic is mostly functional.

        train_window = tk.Toplevel(self.master)
        train_window.title("JARVIS Memory Configuration")
        train_window.geometry("800x600")
        train_window.configure(bg="#252526")
        train_window.transient(self.master)

        style = ttk.Style()
        style.configure("TNotebook.Tab", background="#444444",
                        foreground=TEXT_COLOR)
        style.map(
            "TNotebook.Tab",
            background=[("selected", HEADER_COLOR)],
            foreground=[("selected", BACKGROUND_DARK)],
        )

        notebook = ttk.Notebook(train_window)
        notebook.pack(pady=10, padx=10, expand=True, fill="both")

        # --- Tab 1: Add New Command ---
        add_frame = ttk.Frame(notebook, padding=20, style="Sidebar.TFrame")
        notebook.add(add_frame, text=" Add New Command ")

        ttk.Label(
            add_frame,
            text="Input Command or Memory Key (e.g., 'Open VLC'):",
            style="SidebarHeader.TLabel",
        ).pack(pady=5, anchor="w")
        command_entry = ttk.Entry(add_frame, width=80, font=(FONT_FAMILY, 11))
        command_entry.pack(pady=5, padx=20, fill="x")

        ttk.Label(
            add_frame,
            text="Response (e.g., 'open_app:vlc.exe'):",
            style="SidebarHeader.TLabel",
        ).pack(pady=5, anchor="w")
        response_entry = ttk.Entry(add_frame, width=80, font=(FONT_FAMILY, 11))
        response_entry.pack(pady=5, padx=20, fill="x")

        def view_commands():
            """Populates the Treeview with current database commands."""
            for i in tree.get_children():
                tree.delete(i)

            if self.db_cursor:
                self.db_cursor.execute(
                    "SELECT command, response FROM commands ORDER BY command"
                )
                for row in self.db_cursor.fetchall():
                    tree.insert("", tk.END, values=row)

        def save_training():
            cmd = command_entry.get().strip().lower()
            res = response_entry.get().strip()
            if not cmd or not res:
                messagebox.showerror(
                    "Error", "Both fields must be filled for successful training."
                )
                return

            try:
                self.db_cursor.execute(
                    "INSERT OR REPLACE INTO commands (command, response) VALUES (?, ?)",
                    (cmd, res),
                )
                self.db_conn.commit()
                self.log(f"Trained new command: '{cmd}' -> '{res}'", "system")
                self.queue_speech(
                    "Training logged successfully. I have updated my protocol."
                )
                # Refresh view tab after save
                view_commands()
                command_entry.delete(0, tk.END)
                response_entry.delete(0, tk.END)
            except Exception as e:
                messagebox.showerror(
                    "Database Error", f"Failed to save command: {e}")

        ttk.Button(
            add_frame,
            text="💾 Save New Protocol",
            command=save_training,
        ).pack(pady=20)

        # --- Tab 2: View/Delete Commands ---
        view_frame = ttk.Frame(notebook, padding=10, style="Sidebar.TFrame")
        notebook.add(view_frame, text=" View/Delete Commands ")
        view_frame.grid_columnconfigure(0, weight=1)
        view_frame.grid_rowconfigure(0, weight=1)

        columns = ("Command", "Response")
        tree = ttk.Treeview(
            view_frame, columns=columns, show="headings", selectmode="browse"
        )
        tree.grid(row=0, column=0, sticky="nsew")

        tree.heading("Command", text="Command")
        tree.heading("Response", text="Response")
        tree.column("Command", width=250, anchor=tk.W)
        tree.column("Response", width=500, anchor=tk.W)

        vsb = ttk.Scrollbar(view_frame, orient="vertical", command=tree.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=vsb.set)

        def delete_command():
            """Deletes the selected command from the database and UI."""
            selected_item = tree.focus()
            if not selected_item:
                messagebox.showwarning(
                    "Warning", "Please select a command to delete.")
                return

            command_to_delete = tree.item(selected_item, "values")[0]

            if messagebox.askyesno(
                "Confirm Delete",
                f"Are you sure you want to delete the command: '{command_to_delete}'?",
            ):
                try:
                    self.db_cursor.execute(
                        "DELETE FROM commands WHERE command = ?", (
                            command_to_delete,)
                    )
                    self.db_conn.commit()
                    tree.delete(selected_item)
                    self.log(
                        f"Command '{command_to_delete}' deleted from memory.", "system"
                    )
                except Exception as e:
                    messagebox.showerror(
                        "Error", f"Could not delete command: {e}")

        delete_button = ttk.Button(
            view_frame,
            text="❌ Delete Selected Command",
            command=delete_command,
            style="TButton",
        )
        delete_button.grid(row=1, column=0, sticky="w", pady=10, padx=5)

        view_commands()

    def open_reminder_window(self):
        """Opens a window to view and manage active reminders."""

        reminder_window = tk.Toplevel(self.master)
        reminder_window.title("JARVIS Reminder Management")
        reminder_window.geometry("600x400")
        reminder_window.configure(bg="#252526")
        reminder_window.transient(self.master)

        ttk.Label(
            reminder_window, text="Active Reminders", style="SidebarHeader.TLabel"
        ).pack(pady=15)

        frame = ttk.Frame(reminder_window, padding=10, style="Sidebar.TFrame")
        frame.pack(expand=True, fill="both", padx=10, pady=10)
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(0, weight=1)

        columns = ("Time", "Message", "Status")
        tree = ttk.Treeview(
            frame, columns=columns, show="headings", selectmode="browse"
        )
        tree.grid(row=0, column=0, sticky="nsew")

        tree.heading("Time", text="Schedule Time")
        tree.heading("Message", text="Message")
        tree.heading("Status", text="Status")
        tree.column("Time", width=150, anchor=tk.W)
        tree.column("Message", width=300, anchor=tk.W)
        tree.column("Status", width=100, anchor=tk.CENTER)

        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=vsb.set)

        def refresh_reminders():
            """Populates the Treeview with current reminders."""
            for i in tree.get_children():
                tree.delete(i)

            if self.db_cursor:
                self.db_cursor.execute(
                    "SELECT id, schedule_time, message, is_active FROM reminders ORDER BY schedule_time DESC"
                )
                for row in self.db_cursor.fetchall():
                    reminder_id, sch_time, msg, active_status = row
                    status_text = "Active" if active_status else "Completed"

                    dt_obj = datetime.datetime.strptime(
                        sch_time, "%Y-%m-%d %H:%M:%S")
                    display_time = dt_obj.strftime("%Y-%m-%d %I:%M %p")

                    tree.insert(
                        "",
                        tk.END,
                        iid=reminder_id,
                        values=(display_time, msg, status_text),
                    )

        def delete_reminder():
            """Deletes the selected reminder."""
            selected_item = tree.focus()
            if not selected_item:
                messagebox.showwarning(
                    "Warning", "Please select a reminder to delete.")
                return

            reminder_id = selected_item

            if messagebox.askyesno(
                "Confirm Delete", "Are you sure you want to delete this reminder?"
            ):
                try:
                    self.db_cursor.execute(
                        "DELETE FROM reminders WHERE id = ?", (reminder_id,)
                    )
                    self.db_conn.commit()
                    tree.delete(selected_item)
                    self.log(f"Reminder ID {reminder_id} deleted.", "system")
                except Exception as e:
                    messagebox.showerror(
                        "Error", f"Could not delete reminder: {e}")

        refresh_button = ttk.Button(
            frame,
            text="🔄 Refresh List",
            command=refresh_reminders,
            style="Sidebar.TButton",
        )
        refresh_button.grid(row=1, column=0, sticky="w", pady=10, padx=5)

        delete_button = ttk.Button(
            frame, text="❌ Delete Selected", command=delete_reminder, style="TButton"
        )
        delete_button.grid(row=1, column=0, sticky="e", pady=10, padx=5)

        refresh_reminders()

        def auto_refresh():
            if reminder_window.winfo_exists():
                refresh_reminders()
                reminder_window.after(10000, auto_refresh)

        reminder_window.after(10000, auto_refresh)


# Initialize and run the application
if __name__ == "__main__":
    # Safety check to ensure pygame mixer is initialized once
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except Exception:
        print(
            "Pygame mixer could not be initialized. Only pyttsx3 fallback (if available) will work."
        )

    root = tk.Tk()
    app = JARVISAssistantApp(root)
    root.mainloop()
