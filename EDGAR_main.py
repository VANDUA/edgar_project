from dataclasses import dataclass
import ctypes
import json
import os
import queue
import random
import re
import sqlite3
import stat
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import webbrowser
from ctypes import wintypes
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, simpledialog
from typing import Optional

from PIL import Image, ImageTk
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer


APP_DIR = Path(__file__).resolve().parent
SPRITE_DIR = APP_DIR / "RAVEN_SPRITES"
NOTES_FILE = Path.home() / ".edgar_companion_notes.json"
CHECKLIST_FILE = Path.home() / ".edgar_companion_checklist.json"
INDEX_DATABASE = Path.home() / ".edgar_companion_search.sqlite3"
SEARCH_PAGE_SIZE = 200
IGNORED_SEARCH_DIRECTORIES = frozenset(
    {
        "$recycle.bin",
        "$windows.~bt",
        "system volume information",
        "windows.old",
        "winsxs",
        "softwaredistribution",
        "node_modules",
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".venv",
        "venv",
        ".cache",
        "cache",
        "caches",
        "temp",
        "tmp",
    }
)


class FileIndexEventHandler(FileSystemEventHandler):
    def __init__(self, events):
        super().__init__()
        self.events = events

    def on_created(self, event):
        self.events.put(
            ("scan" if event.is_directory else "upsert", event.src_path)
        )

    def on_modified(self, event):
        if not event.is_directory:
            self.events.put(("upsert", event.src_path))

    def on_deleted(self, event):
        self.events.put(
            ("delete_tree" if event.is_directory else "delete", event.src_path)
        )

    def on_moved(self, event):
        self.events.put(
            ("delete_tree" if event.is_directory else "delete", event.src_path)
        )
        self.events.put(
            ("scan" if event.is_directory else "upsert", event.dest_path)
        )

# Desktop companion layout
TRANSPARENT_COLOR = "#ff00ff"
COMPANION_WIDTH = 340
TEXT_WIDTH = 292
SPRITE_SIZE = 190

# UI theme
COLORS = {
    "background": "#191426",
    "panel": "#261d38",
    "panel_light": "#382b50",
    "accent": "#d8b45a",
    "text": "#f5f0e6",
    "muted": "#b9adc8",
    "user_bubble": "#49365e",
    "assistant_bubble": "#302641",
}

# Sprite sequences, keyed by animation name
ANIMATIONS = {
    "idle": [
        "Idle_1",
        "Idle_2",
        "Idle_3",
        "Idle_4",
        "Blink",
        "Sit",
        "Idle_5",
    ],
    "idle_look": ["Idle_1", "Look_Left", "Idle_2", "Look_Right", "Idle_3"],
    "blink": ["Blink"],
    "happy": ["Happy", "Happy_2", "Blink"],
    "angry": ["Angry"],
    "sad": ["Sad"],
    "shocked": ["Shocked"],
    "curious": ["Curious", "Look_Left", "Look_Right"],
    "confused": ["Curious", "Confused", "Dizzy"],
    "excited": ["Excited", "Happy_2", "Excited"],
    "surprised": ["Surprised", "Curious"],
    "think": ["Think", "Idea", "Think"],
    "tired": ["Tired", "Weary", "Blink"],
    "sleep": ["Sleep", "Dream", "Sleep"],
    "stretch": ["Flap_1", "Flap_2", "Flap_3"],
    "preen": ["Wave_2"],
    "sit": ["Sit"],
    "wave": ["Wave_1", "Wave_2", "Wave_1"],
    "point": ["Point"],
    "drink": ["Drink"],
    "read": ["Read"],
    "present": ["Look_Left", "Look_Right", "Present"],
    "laugh": ["Laugh", "Happy_2"],
    "sing": ["Sing"],
    "magic": ["Magic"],
    "look_left": ["Look_Left"],
    "look_right": ["Look_Right"],
    "turn_left": ["Turn_Back", "Look_Left"],
    "turn_right": ["Turn_Back", "Look_Right"],
    "walk": ["Walk_1", "Walk_2", "Walk_3", "Walk_4", "Walk_5"],
    "run": ["Run_1", "Run_2", "Run_1"],
    "jump": ["Take_Off", "Flap_1", "Flap_2", "Idle_1"],
    "fall": ["Fall"],
    "land": ["Fall", "Idle_1"],
    "take_off": ["Take_Off", "Flap_1"],
    "fly": ["Take_Off", "Flap_1", "Flap_2", "Flap_3", "Hover", "Flap_2"],
    "hover": ["Hover", "Flap_2", "Hover"],
}

ANIMATION_FRAME_DELAYS = {
    "idle": 620,
    "idle_look": 580,
    "blink": 140,
    "happy": 420,
    "angry": 520,
    "sad": 680,
    "shocked": 380,
    "curious": 520,
    "confused": 520,
    "excited": 350,
    "surprised": 420,
    "think": 700,
    "tired": 700,
    "sleep": 1000,
    "stretch": 400,
    "preen": 700,
    "sit": 650,
    "wave": 300,
    "point": 450,
    "drink": 700,
    "read": 560,
    "present": 560,
    "laugh": 320,
    "sing": 500,
    "magic": 500,
    "look_left": 550,
    "look_right": 550,
    "turn_left": 500,
    "turn_right": 500,
    "walk": 145,
    "run": 85,
    "jump": 280,
    "fall": 450,
    "land": 400,
    "take_off": 220,
    "fly": 150,
    "hover": 420,
}

# Durations are milliseconds. None means there is no timed cutoff.
ANIMATION_DURATIONS = {
    "idle": None,
    "idle_look": 4800,
    "blink": 550,
    "happy": 2600,
    "angry": 3000,
    "sad": 4500,
    "shocked": 1800,
    "curious": 3500,
    "confused": 4000,
    "excited": 2500,
    "surprised": 2000,
    "think": 6500,
    "tired": 6500,
    "sleep": None,
    "stretch": 5000,
    "preen": 7500,
    "sit": 9000,
    "wave": 2200,
    "point": 2800,
    "drink": 7000,
    "read": 22000,
    "present": 6500,
    "laugh": 2400,
    "sing": 7000,
    "magic": 7000,
    "look_left": 2000,
    "look_right": 2000,
    "turn_left": 2800,
    "turn_right": 2800,
    "walk": None,
    "run": None,
    "jump": 2600,
    "fall": 1800,
    "land": 2000,
    "take_off": 2800,
    "fly": 9000,
    "hover": 6500,
}

LOOPING_ANIMATIONS = {
    "idle_look",
    "happy",
    "curious",
    "confused",
    "excited",
    "surprised",
    "think",
    "tired",
    "sleep",
    "stretch",
    "wave",
    "present",
    "laugh",
    "fly",
    "hover",
}

# Phrases that request a sprite animation
ANIMATION_COMMANDS = {
    "angry": "angry",
    "blink": "blink",
    "confused": "confused",
    "curious": "curious",
    "drink": "drink",
    "excited": "excited",
    "fall": "fall",
    "fly": "fly",
    "happy": "happy",
    "hover": "hover",
    "idle": "idle",
    "jump": "jump",
    "land": "land",
    "laugh": "laugh",
    "magic": "magic",
    "look around": "idle_look",
    "look left": "look_left",
    "look right": "look_right",
    "point": "point",
    "preen": "preen",
    "present": "present",
    "read": "read",
    "run": "run",
    "run across the screen": "run",
    "sad": "sad",
    "sing": "sing",
    "shocked": "shocked",
    "sit": "sit",
    "sleep": "sleep",
    "stretch": "stretch",
    "surprised": "surprised",
    "take off": "take_off",
    "think": "think",
    "tired": "tired",
    "turn left": "turn_left",
    "turn right": "turn_right",
    "walk": "walk",
    "walk across the screen": "walk",
    "wave": "wave",
}

ANIMATION_COMMAND_PREFIXES = (
    "",
    "please ",
    "edgar ",
    "make edgar ",
    "please make edgar ",
    "can you ",
    "could you ",
    "can you make edgar ",
    "could you make edgar ",
    "play ",
    "show ",
    "perform ",
    "do ",
)

# Local assistant command phrases and patterns
HELP_COMMANDS = {
    "help",
    "help me",
    "commands",
    "list commands",
    "show commands",
    "what can you do",
    "what can you help with",
    "what can you help me with",
}
WEB_SEARCH_PREFIXES = (
    r"search\s+(?:(?:the|on)\s+)?(?:web|internet|online|google)(?:\s+for)?",
    r"(?:web|internet|online)\s+search(?:\s+for)?",
    r"look\s+up",
    r"find\s+(?:online|on\s+google)(?:\s+for)?",
    r"google",
)
APPLICATION_COMMANDS = {
    "browser": "https://www.google.com",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "notepad": "notepad.exe",
    "text editor": "notepad.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "paint": "mspaint.exe",
    "task manager": "taskmgr.exe",
    "terminal": "wt.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
}
ACCESS_ERRORS_MARKER = "\nAccess errors:\n"
LIST_NOTES_COMMANDS = {"show notes", "list notes", "my notes", "show my notes"}
LIST_CHECKLIST_COMMANDS = {
    "checklist",
    "show checklist",
    "list checklist",
    "my checklist",
}
TIME_PATTERN = re.compile(r"\b(time|clock)\b")
DATE_PATTERN = re.compile(r"\b(date|today|day)\b")
TIMER_PATTERN = re.compile(
    r"\b(?:set\s+)?(?:a\s+)?timer(?:\s+for)?\s+(\d+)\s+(seconds?|minutes?)\b"
)
NOTE_PATTERN = re.compile(
    r"^(?:remember(?:\s+to)?|add\s+(?:a\s+)?note|note)\s+(.+)$",
    flags=re.IGNORECASE,
)
CHECKLIST_ADD_PATTERN = re.compile(
    r"^(?:(?:add\s+(?:to\s+checklist|checklist\s+item)|"
    r"checklist\s+add|add\s+checklist\s+item)\s+(?P<leading>.+)|"
    r"add\s+(?P<trailing>.+?)\s+to\s+(?:my\s+)?checklist)$",
    flags=re.IGNORECASE,
)
CHECKLIST_DONE_PATTERN = re.compile(
    r"^(?:check\s+off|complete\s+checklist\s+item|finish\s+checklist\s+item)\s+(.+)$",
    flags=re.IGNORECASE,
)
NOTE_REMOVE_PATTERN = re.compile(
    r"^(?:remove|delete|forget)\s+(?:(?:the|a)\s+)?"
    r"(?:note\s+(?P<leading>.+)|(?P<trailing>.+?)\s+from\s+(?:(?:my|the)\s+)?notes?)$",
    flags=re.IGNORECASE,
)
CHECKLIST_REMOVE_PATTERN = re.compile(
    r"^(?:remove|delete)\s+(?:(?:the|a)\s+)?"
    r"(?:checklist\s+item\s+(?P<leading>.+)|"
    r"(?P<trailing>.+?)\s+from\s+(?:(?:my|the)\s+)?checklist)$",
    flags=re.IGNORECASE,
)

# Behaviors Edgar may perform while the chat window is closed
AUTONOMOUS_ANIMATIONS = (
    "idle_look",
    "blink",
    "happy",
    "angry",
    "sad",
    "shocked",
    "curious",
    "confused",
    "excited",
    "surprised",
    "think",
    "tired",
    "sleep",
    "stretch",
    "preen",
    "sit",
    "wave",
    "point",
    "drink",
    "read",
    "present",
    "laugh",
    "look_left",
    "look_right",
    "turn_left",
    "turn_right",
    "jump",
    "hover",
)

# Editable local conversation responses, grouped by intent.
@dataclass(frozen=True)
class LocalResponseCategory:
    triggers: tuple[str, ...]
    replies: tuple[str, ...]
    mood: str


LOCAL_RESPONSES = {
    "greetings": LocalResponseCategory(
        triggers=(
            "hello",
            "hi",
            "hey",
            "hey edgar",
            "good morning",
            "good afternoon",
            "good evening",
        ),
        replies=(
            "Hello. What can I help with? I was just doing nothing in particular.",
            "Hi there. Ready when you are, which is more organized than I can claim.",
            "Hey. What shall we tackle? Preferably one thing at a time.",
        ),
        mood="happy",
    ),
    "identity": LocalResponseCategory(
        triggers=(
            "who are you",
            "what is your name",
            "whats your name",
            "what are you",
        ),
        replies=(
            "I'm Edgar, your desktop companion. I can chat offline, set timers, "
            "keep notes and checklists, search files, and perform the occasional "
            "animation. A surprisingly employable bird.",
            "I'm Edgar. I live on your desktop and work locally. Ask for help "
            "if you'd like the full list of my modest talents.",
        ),
        mood="wave",
    ),
    "check_in": LocalResponseCategory(
        triggers=(
            "how are you",
            "how are you doing",
            "how are you feeling",
            "how is your day",
        ),
        replies=(
            "I'm doing all right, thanks for asking. The desktop remains under "
            "control, more or less.",
            "Quite well for a small collection of code and feathers. How can I help?",
        ),
        mood="curious",
    ),
    "thanks": LocalResponseCategory(
        triggers=("thank you", "thanks", "thx"),
        replies=(
            "You're welcome. I'll try not to let the praise go to my head.",
            "Of course. That's what I'm here for, apparently.",
        ),
        mood="happy",
    ),
    "farewells": LocalResponseCategory(
        triggers=("goodbye", "bye", "see you later"),
        replies=(
            "Goodbye for now. I'll be here, pretending not to wait.",
            "See you later. Try not to miss the desktop ambiance too much.",
        ),
        mood="wave",
    ),
    "jokes": LocalResponseCategory(
        triggers=("tell me a joke", "joke", "make me laugh"),
        replies=(
            "Why did Edgar sit by the computer? Someone had to keep an eye on the "
            "mouse. Apparently.",
            "I tried to write a joke about RAM, but forgot halfway through. "
            "A memory issue, naturally.",
            "Why was the computer cold? It left its Windows open. Yes, I know.",
        ),
        mood="laugh",
    ),
    "encouragement": LocalResponseCategory(
        triggers=("i need motivation", "encourage me", "cheer me up"),
        replies=(
            "One small step at a time. It still counts, even when it's tedious.",
            "You've got this. Probably. Take a breath, then try the next small step.",
        ),
        mood="happy",
    ),
    "boredom": LocalResponseCategory(
        triggers=("im bored", "i am bored", "bored"),
        replies=(
            "Bored, are we? I can suggest something, or perform an animation. "
            "My options are extensive by desktop standards.",
            "We could try a small task, a fun fact, or one of my animations. "
            "A thrilling menu of possibilities.",
        ),
        mood="excited",
    ),
    "compliments": LocalResponseCategory(
        triggers=("you are cute", "you are helpful", "good job", "nice work"),
        replies=(
            "Thank you. I wasn't expecting praise, but I'll accept it gracefully.",
            "That's kind of you. I'll try not to become insufferable about it.",
        ),
        mood="happy",
    ),
    "plans": LocalResponseCategory(
        triggers=("what should i do", "help me focus", "where do i start"),
        replies=(
            "Pick one small thing and start there. Annoyingly, it often works.",
            "A short checklist might help. I can keep one, since apparently I'm "
            "the organized one here.",
        ),
        mood="think",
    ),
    "weather": LocalResponseCategory(
        triggers=("how is the weather", "whats the weather", "weather outside"),
        replies=(
            "I wouldn't know; I'm offline. The window may have better information.",
            "Weather isn't among my talents. Ask me about files instead; less sky.",
        ),
        mood="confused",
    ),
    "wellbeing": LocalResponseCategory(
        triggers=(
            "i am sad", "im sad", "i feel sad",
            "i am stressed", "im stressed", "i feel stressed",
            "i am tired", "im tired", "i feel tired",
            "i am anxious", "im anxious", "i feel anxious",
        ),
        replies=(
            "That sounds like a lot. Maybe take one small thing at a time; "
            "you don't have to solve everything this minute.",
            "I'm sorry it's a rough moment. A short break and a little breathing "
            "might help. I can keep you company, at least.",
            "Even I know some days are harder than others. Be kind to yourself, "
            "all right?",
        ),
        mood="sad",
    ),
    "curiosity": LocalResponseCategory(
        triggers=(
            "what is your favorite color", "whats your favorite color",
            "what is your favorite animal", "whats your favorite animal",
            "do you like ravens", "are you a raven",
        ),
        replies=(
            "Yellow, probably. It looks rather nice against the desktop.",
            "Ravens, naturally. I'm not biased. Much.",
            "I am a raven-shaped desktop companion. The technical details are "
            "less interesting than the feathers.",
        ),
        mood="curious",
    ),
    "presence": LocalResponseCategory(
        triggers=("are you there", "are you listening", "can you hear me", "are you awake"),
        replies=(
            "I'm right here. Quietly, until you need something.",
            "Awake enough to answer. What can I do for you?",
            "I got your message. Well, I read it. Close enough.",
        ),
        mood="curious",
    ),
    "apologies": LocalResponseCategory(
        triggers=("sorry", "i apologize", "my apologies"),
        replies=(
            "It's all right. No dramatic apology required.",
            "Apology accepted. I shall attempt to recover.",
            "No worries. We have more important things to do, presumably.",
        ),
        mood="happy",
    ),
    "good_night": LocalResponseCategory(
        triggers=("good night", "goodnight", "sleep well"),
        replies=(
            "Good night. I'll keep watch over the desktop. Someone has to.",
            "Rest well. Try not to dream about spreadsheets; that's my job.",
        ),
        mood="sleep",
    ),
    "affirmations": LocalResponseCategory(
        triggers=("are you sure", "do you agree", "does that make sense"),
        replies=(
            "As sure as I can be without pretending to know everything.",
            "It makes sense to me. I am, after all, a bird on a desktop.",
            "I think so. If you meant something specific, try asking another way.",
        ),
        mood="think",
    ),
    "feelings": LocalResponseCategory(
        triggers=(
            "do you have feelings",
            "do you have emotions",
            "are you real",
            "are you a real person",
            "how old are you",
        ),
        replies=(
            "I'm software with a raven sprite and a rather particular personality. "
            "Real enough to keep you company, I suppose.",
            "I don't have feelings the way you do, but I can still try to be "
            "helpful. Don't tell the other ravens.",
            "Old enough to know better, young enough to keep trying. The exact "
            "number is somewhere in the code.",
        ),
        mood="curious",
    ),
    "interesting_facts": LocalResponseCategory(
        triggers=("tell me a fun fact", "tell me something interesting", "fun fact"),
        replies=(
            "Ravens can recognize human faces. I try not to let that go to my head.",
            "A group of ravens is sometimes called an unkindness. Needlessly "
            "dramatic, if you ask me.",
            "Ravens are excellent problem-solvers. I'd demonstrate, but this "
            "desktop is short on puzzles.",
        ),
        mood="think",
    ),
}

# Assistant help copy. Keep command examples aligned with the parsers below.
HELP_RESPONSE = (
    "Of course. Here's what I can do, while remaining impressively offline:\n"
    "• Search the internet: “search the web for raven facts”, “internet search "
    "for weather”, or “google cinnamon rolls”. I'll open a Google results page "
    "in your default browser (Google Chrome if that's your default).\n"
    "• Search your computer for files: “search budget” or “search report in "
    "C:\\Users\\Me\\Documents”. This searches the local file index, not the web.\n"
    "• Open files or applications by name: “open budget” or “open Notepad”. "
    "I check the Desktop first, then search indexed drives; double-click a result "
    "to open it.\n"
    "• Quickly launch apps: “open Calculator”, “open File Explorer”, “open "
    "Chrome”, “open Paint”, “open Task Manager”, or “open Terminal”.\n"
    "• Open a document with “open new document” (choose a file), then save or "
    "close the selected window's document with “save document” or “close file”.\n"
    "• Close the selected window or application with “close window” or "
    "“close application”. Open Tools > Files and windows for document actions "
    "and the Current windows list.\n"
    "• Keep notes: “remember to stretch”, “show notes”, “remove note stretch”, "
    "or “remove stretch from notes”.\n"
    "• Keep a checklist: “add call the dentist to checklist”, “show checklist”, "
    "“check off call the dentist”, or “remove call the dentist from checklist”.\n"
    "• Tell the time/date (“time”, “date”) and set timers such as “set a timer "
    "for 5 minutes” (up to 24 hours; I do have limits).\n"
    "• Perform animations: angry, blink, confused, curious, drink, excited, fall, "
    "fly, happy, hover, idle, jump, land, laugh, magic, look around/left/right, "
    "point, preen, present, read, run, sad, sing, shocked, sit, sleep, stretch, "
    "surprised, take off, think, tired, turn left/right, walk, or wave. Try "
    "“wave” or “walk across the screen”.\n"
    "• Chat offline: greetings, thanks, farewells, identity, how I am, jokes, "
    "encouragement, boredom, compliments, focus/planning, and weather (I am "
    "offline, not omniscient). Try “hello”, “thanks”, “goodbye”, “who are you?”, "
    "“tell me a joke”, “tell me a fun fact”, “cheer me up”, “I feel stressed”, "
    "“are you there?”, “good night”, “I'm bored”, or “what should I do?”.\n"
    "• Use the Tools menu above the conversation for shortcuts. Click Edgar to "
    "open this assistant, drag him to move him, and right-click for Always on "
    "top or Exit. A tidy arrangement, at last."
)

RETURN_TO_IDLE_PHRASES = (
    "There. Back to minding my own business. Mostly.",
    "I'll be here, pretending not to wait. Take your time.",
    "Useful, I hope. I do try, occasionally.",
    "Quiet again. I shall remain suspicious.",
    "I'll sit here and look helpful. It's a start.",
)
RETURN_TO_IDLE_DELAY_MS = (18_000, 26_000)


class FileIndexService:
    def __init__(self, database_path):
        self.database_path = Path(database_path)
        self.roots = []
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.index_ready = threading.Event()
        self.index_changed = threading.Event()
        self.errors = []
        self.error_set = set()
        self.errors_lock = threading.Lock()
        self.status_lock = threading.Lock()
        self.indexing = True
        self.observer = None
        self.worker = None
        self.initialization_error = None
        self.ignored_paths = {
            os.path.normcase(os.path.abspath(str(self.database_path) + suffix))
            for suffix in ("", "-wal", "-shm")
        }
        try:
            self._initialize_database()
        except sqlite3.Error as error:
            self.initialization_error = str(error)
            self._record_error(f"File index database error: {error}")
            self.indexing = False
            self.index_ready.set()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=2)
        connection.execute("PRAGMA busy_timeout = 2000")
        return connection

    def _initialize_database(self):
        with sqlite3.connect(self.database_path, timeout=2) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS indexed_files (
                    id INTEGER PRIMARY KEY,
                    path TEXT NOT NULL,
                    path_key TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    name_key TEXT NOT NULL,
                    modified_ns INTEGER NOT NULL,
                    size INTEGER NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS file_index
                USING fts5(path, name, tokenize='unicode61')
                """
            )

    def start(self, roots, startup_errors=()):
        self.roots = list(roots)
        for error in startup_errors:
            self._record_error(error)
        if self.initialization_error is not None:
            return

        self.worker = threading.Thread(
            target=self._run,
            name="EdgarFileIndexer",
            daemon=True,
        )
        try:
            self.worker.start()
        except RuntimeError as error:
            self._record_error(f"File indexing couldn't be started: {error}")
            self._set_indexing(False)
            self.index_ready.set()

    def _record_error(self, error):
        message = str(error)
        with self.errors_lock:
            if message not in self.error_set:
                self.error_set.add(message)
                self.errors.append(message)

    def _set_indexing(self, value):
        with self.status_lock:
            self.indexing = value

    def status(self):
        with self.status_lock:
            indexing = self.indexing
        with self.errors_lock:
            errors = list(self.errors)
        return indexing, errors

    def _start_observer(self):
        handler = FileIndexEventHandler(self.events)
        observer = Observer()
        watched_roots = 0
        for root in self.roots:
            try:
                observer.schedule(handler, str(root), recursive=True)
                watched_roots += 1
            except (OSError, RuntimeError, ValueError) as error:
                self._record_error(f"Couldn't monitor '{root}': {error}")

        if watched_roots:
            try:
                observer.start()
                self.observer = observer
            except (OSError, RuntimeError) as error:
                observer.stop()
                self._record_error(f"File monitoring couldn't start: {error}")

    def _index_file(self, connection, path):
        path_text = os.path.abspath(os.fspath(path))
        path_key = os.path.normcase(path_text)
        if path_key in self.ignored_paths:
            return
        if any(
            part.casefold() in IGNORED_SEARCH_DIRECTORIES
            for part in Path(path_text).parent.parts
        ):
            self._delete_path(connection, path_text)
            return

        try:
            file_stat = Path(path_text).stat()
        except FileNotFoundError:
            self._delete_path(connection, path_text)
            return
        except OSError as error:
            self._record_error(error)
            return
        if not stat.S_ISREG(file_stat.st_mode):
            return

        name = Path(path_text).name
        name_key = name.casefold()
        existing = connection.execute(
            """
            SELECT id, path, modified_ns, size
            FROM indexed_files
            WHERE path_key = ?
            """,
            (path_key,),
        ).fetchone()
        if existing is not None:
            row_id, previous_path, modified_ns, size = existing
            if (
                previous_path == path_text
                and modified_ns == file_stat.st_mtime_ns
                and size == file_stat.st_size
            ):
                return
            connection.execute("DELETE FROM file_index WHERE rowid = ?", (row_id,))
            connection.execute(
                """
                UPDATE indexed_files
                SET path = ?, name = ?, name_key = ?, modified_ns = ?, size = ?
                WHERE id = ?
                """,
                (
                    path_text,
                    name,
                    name_key,
                    file_stat.st_mtime_ns,
                    file_stat.st_size,
                    row_id,
                ),
            )
        else:
            cursor = connection.execute(
                """
                INSERT INTO indexed_files
                    (path, path_key, name, name_key, modified_ns, size)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    path_text,
                    path_key,
                    name,
                    name_key,
                    file_stat.st_mtime_ns,
                    file_stat.st_size,
                ),
            )
            row_id = cursor.lastrowid

        connection.execute(
            "INSERT INTO file_index (rowid, path, name) VALUES (?, ?, ?)",
            (row_id, path_text, name),
        )

    def _delete_path(self, connection, path, include_children=False):
        path_key = os.path.normcase(os.path.abspath(os.fspath(path)))
        if include_children:
            prefix = path_key.rstrip(os.sep) + os.sep
            rows = connection.execute(
                """
                SELECT id FROM indexed_files
                WHERE path_key = ? OR substr(path_key, 1, ?) = ?
                """,
                (path_key, len(prefix), prefix),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT id FROM indexed_files WHERE path_key = ?",
                (path_key,),
            ).fetchall()

        for (row_id,) in rows:
            connection.execute("DELETE FROM file_index WHERE rowid = ?", (row_id,))
            connection.execute("DELETE FROM indexed_files WHERE id = ?", (row_id,))

    def _scan_tree(self, connection, root):
        root = Path(root)
        if root.is_file():
            self._index_file(connection, root)
            return
        if not root.is_dir():
            self._record_error(f"'{root}' is not an accessible folder.")
            return
        if root.name.casefold() in IGNORED_SEARCH_DIRECTORIES:
            self._delete_path(connection, root, include_children=True)
            return

        processed = 0
        pending_directories = [root]
        while pending_directories:
            if self.stop_event.is_set():
                return
            directory = pending_directories.pop()
            try:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        if self.stop_event.is_set():
                            return
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if entry.name.casefold() in IGNORED_SEARCH_DIRECTORIES:
                                    self._delete_path(
                                        connection,
                                        entry.path,
                                        include_children=True,
                                    )
                                else:
                                    pending_directories.append(Path(entry.path))
                            elif entry.is_file():
                                self._index_file(connection, entry.path)
                                processed += 1
                                if processed % 250 == 0:
                                    connection.commit()
                                    self.index_changed.set()
                        except OSError as error:
                            self._record_error(error)
            except OSError as error:
                self._record_error(error)

    def _process_event(self, connection, kind, path):
        if kind == "upsert":
            self._index_file(connection, path)
        elif kind == "delete":
            self._delete_path(connection, path)
        elif kind == "delete_tree":
            self._delete_path(connection, path, include_children=True)
        elif kind == "scan":
            self._scan_tree(connection, path)

    def _drain_pending_events(self, connection):
        processed = 0
        while not self.stop_event.is_set():
            try:
                kind, path = self.events.get_nowait()
            except queue.Empty:
                break
            self._process_event(connection, kind, path)
            processed += 1
            if processed % 100 == 0:
                connection.commit()
                self.index_changed.set()

    def _run(self):
        connection = None
        try:
            connection = self._connect()
            self._start_observer()
            for root in self.roots:
                if self.stop_event.is_set():
                    break
                self._scan_tree(connection, root)
                connection.commit()
                self.index_changed.set()
            self._drain_pending_events(connection)
            connection.commit()
            self.index_changed.set()
            self._set_indexing(False)
            self.index_ready.set()

            while not self.stop_event.is_set():
                try:
                    kind, path = self.events.get(timeout=0.25)
                except queue.Empty:
                    continue
                self._process_event(connection, kind, path)
                for _ in range(99):
                    try:
                        kind, path = self.events.get_nowait()
                    except queue.Empty:
                        break
                    self._process_event(connection, kind, path)
                connection.commit()
                self.index_changed.set()
        except sqlite3.Error as error:
            self._record_error(f"File index database error: {error}")
            self._set_indexing(False)
        finally:
            self._set_indexing(False)
            self.index_ready.set()
            self.index_changed.set()
            if connection is not None:
                connection.close()
            if self.observer is not None:
                self.observer.stop()

    def search(
        self,
        query,
        exact_name=False,
        root=None,
        after_id=0,
        limit=SEARCH_PAGE_SIZE,
    ):
        indexing, errors = self.status()
        if self.initialization_error is not None:
            return [], after_id, False, indexing, errors

        terms = re.findall(r"\w+", query, flags=re.UNICODE)
        if not terms:
            return [], after_id, False, indexing, errors
        if exact_name:
            match_query = " AND ".join(
                f'name : "{term}"*' for term in terms
            )
        else:
            match_query = " AND ".join(f'"{term}"*' for term in terms)

        conditions = ["file_index MATCH ?"]
        parameters: list[str | int] = [match_query]
        if after_id:
            conditions.append("file_index.rowid > ?")
            parameters.append(after_id)
        if exact_name:
            query_name = query.casefold()
            extension_prefix = query_name + "."
            conditions.append(
                "(indexed_files.name_key = ? OR "
                "substr(indexed_files.name_key, 1, length(?)) = ?)"
            )
            parameters.extend((query_name, extension_prefix, extension_prefix))
        if root is not None:
            root_key = os.path.normcase(os.path.abspath(os.fspath(root)))
            root_prefix = root_key.rstrip(os.sep) + os.sep
            conditions.append(
                "(indexed_files.path_key = ? OR "
                "substr(indexed_files.path_key, 1, length(?)) = ?)"
            )
            parameters.extend((root_key, root_prefix, root_prefix))
        where_clause = " AND ".join(conditions)

        connection = None
        try:
            connection = self._connect()
            rows = connection.execute(
                f"""
                SELECT indexed_files.id, indexed_files.path
                FROM file_index
                JOIN indexed_files ON indexed_files.id = file_index.rowid
                WHERE {where_clause}
                ORDER BY file_index.rowid
                LIMIT ?
                """,
                parameters + [limit + 1],
            ).fetchall()
        except sqlite3.Error as error:
            errors.append(f"File index search error: {error}")
            return [], after_id, False, indexing, errors
        finally:
            if connection is not None:
                connection.close()
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_after_id = rows[-1][0] if rows else after_id
        return (
            [(row_id, path) for row_id, path in rows],
            next_after_id,
            has_more,
            indexing,
            errors,
        )

    def close(self):
        self.stop_event.set()
        self.index_ready.set()
        if self.observer is not None:
            self.observer.stop()


class EdgarCompanion:
    # Window setup and sprite assets
    def __init__(self):
        self.root = tk.Tk()
        self.chat_scroll_tag = f"EdgarChatScroll{id(self)}"
        self.root.bind_class(
            self.chat_scroll_tag, "<MouseWheel>", self._on_chat_mousewheel
        )
        self.root.bind_class(
            self.chat_scroll_tag, "<Button-4>", self._on_chat_mousewheel
        )
        self.root.bind_class(
            self.chat_scroll_tag, "<Button-5>", self._on_chat_mousewheel
        )
        self.root.title("Edgar")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=TRANSPARENT_COLOR)
        self.root.wm_attributes("-transparentcolor", TRANSPARENT_COLOR)

        self.sprite_frames = self._load_sprites()
        self.current_animation = "idle"
        self.current_frame = 0
        self.animation_job = None
        self.animation_deadline = None
        self.behavior_job = None
        self.movement_job = None
        self.movement_target_x = None
        self.movement_target_y = None
        self.travel_mode = None
        self.timer_jobs = set()
        self.search_queue = queue.Queue()
        self.search_page_queue = queue.Queue()
        self.search_in_progress = False
        self.search_progress_job = None
        self.search_page_job = None
        self.search_index_job = None
        self.search_generation = 0
        self.active_search = None
        self.search_phase = 0
        self.idle_text_job = None
        self.drag_origin = None
        self.chat_window = None
        self.messages_frame = None
        self.messages_canvas = None
        self.message_entry = None
        self.control_window = None

        screen_x = max(0, self.root.winfo_screenwidth() - COMPANION_WIDTH - 20)
        screen_y = max(0, self.root.winfo_screenheight() - 350)
        self.root.geometry(f"{COMPANION_WIDTH}x300+{screen_x}+{screen_y}")

        self.canvas = tk.Canvas(
            self.root,
            width=COMPANION_WIDTH,
            height=300,
            bg=TRANSPARENT_COLOR,
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self._draw_companion()

        self.canvas.bind("<ButtonPress-1>", self._start_drag)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._finish_drag)
        self.canvas.bind("<Button-3>", self._show_context_menu)
        self.root.bind("<Escape>", lambda _event: self.close())
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.context_menu = tk.Menu(self.root, tearoff=False)
        self.context_menu.add_command(
            label="Open Edgar's assistant", command=self.open_chat
        )
        self.always_on_top = tk.BooleanVar(value=True)
        self.context_menu.add_checkbutton(
            label="Always on top",
            variable=self.always_on_top,
            command=self._toggle_topmost,
        )
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Exit", command=self.close)

        self.file_index = FileIndexService(INDEX_DATABASE)
        search_roots, search_root_errors = self._available_search_roots()
        self.file_index.start(search_roots, search_root_errors)

        self._greet()

    def _load_sprites(self):
        sprites = {}
        sprite_paths = sorted(SPRITE_DIR.glob("*.png"))
        if not sprite_paths:
            raise FileNotFoundError(f"No Edgar sprites found in {SPRITE_DIR}")
        for path in sprite_paths:
            with Image.open(path) as source:
                image = source.convert("RGBA")
            image.thumbnail((190, 190), Image.Resampling.LANCZOS)
            alpha_mask = image.getchannel("A").convert(
                "1", dither=Image.Dither.NONE
            ).convert("L")
            keyed_image = Image.new("RGB", image.size, (255, 0, 255))
            keyed_image.paste(image.convert("RGB"), mask=alpha_mask)
            sprites[path.stem] = ImageTk.PhotoImage(keyed_image)

        required_sprites = {
            frame for frames in ANIMATIONS.values() for frame in frames
        }
        missing_sprites = sorted(required_sprites - sprites.keys())
        if missing_sprites:
            raise FileNotFoundError(
                f"Required Edgar sprites are missing: {', '.join(missing_sprites)}"
            )
        return sprites

    def _draw_companion(self):
        self.bubble_shape = self.canvas.create_polygon(
            *self._bubble_points(70),
            fill=COLORS["panel"],
            smooth=True,
        )
        self.bubble_text = self.canvas.create_text(
            COMPANION_WIDTH // 2,
            20,
            text="Hello. What can I do for you?",
            width=TEXT_WIDTH,
            anchor="n",
            justify="center",
            fill=COLORS["text"],
            font=("Courier", 9),
        )
        self.sprite_item = self.canvas.create_image(
            0, 0, image=self.sprite_frames["Idle_1"]
        )
        self._layout_bubble()

    # Companion layout and mouse controls
    def _bubble_points(self, bottom):
        center = COMPANION_WIDTH // 2
        left = 12
        right = COMPANION_WIDTH - 12
        top = 10
        return (
            left + 14, top,
            right - 14, top,
            right, top + 12,
            right, bottom - 12,
            right - 14, bottom,
            center + 12, bottom,
            center, bottom + 12,
            center - 12, bottom,
            left + 14, bottom,
            left, bottom - 12,
            left, top + 12,
        )

    def _layout_bubble(self):
        self.root.update_idletasks()
        text_bounds = self.canvas.bbox(self.bubble_text)
        if text_bounds is None:
            return

        bubble_bottom = text_bounds[3] + 10
        sprite_top = bubble_bottom + 18
        sprite_center_y = sprite_top + SPRITE_SIZE // 2
        canvas_height = sprite_top + SPRITE_SIZE + 16

        self.canvas.coords(
            self.bubble_shape, *self._bubble_points(bubble_bottom)
        )
        self.canvas.coords(
            self.sprite_item, COMPANION_WIDTH // 2, sprite_center_y
        )
        self.canvas.configure(height=canvas_height)

        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = min(self.root.winfo_x(), max(0, screen_width - COMPANION_WIDTH))
        y = min(
            self.root.winfo_y(),
            max(0, screen_height - canvas_height - 20),
        )
        self.root.geometry(
            f"{COMPANION_WIDTH}x{canvas_height}+{x}+{y}"
        )

    def _start_drag(self, event):
        self._cancel_behavior()
        self._stop_travel()
        self._play_animation("idle", loop=True)
        self.drag_origin = (
            event.x_root,
            event.y_root,
            self.root.winfo_x(),
            self.root.winfo_y(),
        )

    def _drag(self, event):
        if self.drag_origin is None:
            return
        start_x, start_y, window_x, window_y = self.drag_origin
        x = window_x + event.x_root - start_x
        y = window_y + event.y_root - start_y
        self.root.geometry(f"+{x}+{y}")

    def _finish_drag(self, event):
        if self.drag_origin is None:
            return
        start_x, start_y, _window_x, _window_y = self.drag_origin
        was_click = abs(event.x_root - start_x) < 5 and abs(event.y_root - start_y) < 5
        self.drag_origin = None
        if was_click:
            self._greet()
            self.open_chat(preserve_reaction=True)
        else:
            self._schedule_random_behavior()

    def _show_context_menu(self, event):
        self.context_menu.tk_popup(event.x_root, event.y_root)

    def _toggle_topmost(self):
        self.root.attributes("-topmost", self.always_on_top.get())
        if self.chat_window is not None and self.chat_window.winfo_exists():
            self.chat_window.attributes("-topmost", self.always_on_top.get())

    def _set_bubble(self, text, schedule_idle=True):
        if self.idle_text_job is not None:
            self.root.after_cancel(self.idle_text_job)
            self.idle_text_job = None
        self.canvas.itemconfigure(self.bubble_text, text=text)
        self._layout_bubble()
        if schedule_idle:
            self.idle_text_job = self.root.after(
                random.randint(*RETURN_TO_IDLE_DELAY_MS),
                self._return_to_idle_text,
            )

    def _return_to_idle_text(self):
        self.idle_text_job = None
        search_is_active = self.search_in_progress or (
            self.active_search is not None
            and (
                self.active_search.get("indexing", False)
                or self.active_search.get("page_in_progress", False)
            )
        )
        if search_is_active:
            self.idle_text_job = self.root.after(
                random.randint(*RETURN_TO_IDLE_DELAY_MS),
                self._return_to_idle_text,
            )
            return
        self._set_bubble(random.choice(RETURN_TO_IDLE_PHRASES), schedule_idle=False)

    # Animation playback and autonomous movement
    def _play_animation(
        self, name, loop=False, delay=None, duration=None, on_complete=None
    ):
        if self.animation_job is not None:
            self.root.after_cancel(self.animation_job)
            self.animation_job = None
        if delay is None:
            delay = ANIMATION_FRAME_DELAYS[name]
        if duration is None:
            duration = ANIMATION_DURATIONS[name]
        self.current_animation = name
        self.current_frame = 0
        self.animation_deadline = (
            time.monotonic() + duration / 1000 if duration is not None else None
        )
        self._animate(loop, delay, on_complete)

    def _animate(self, loop, delay, on_complete):
        if (
            self.animation_deadline is not None
            and time.monotonic() >= self.animation_deadline
        ):
            self.animation_job = None
            self.animation_deadline = None
            if on_complete is not None:
                on_complete()
            return

        frames = ANIMATIONS[self.current_animation]
        if self.current_frame >= len(frames):
            if loop:
                self.current_frame = 0
            elif self.animation_deadline is not None:
                remaining = max(
                    1,
                    int((self.animation_deadline - time.monotonic()) * 1000),
                )
                self.animation_job = self.root.after(
                    min(delay, remaining),
                    self._animate,
                    loop,
                    delay,
                    on_complete,
                )
                return
            else:
                self.animation_job = None
                if on_complete is not None:
                    on_complete()
                return

        frame_name = frames[self.current_frame]
        self.canvas.itemconfigure(self.sprite_item, image=self.sprite_frames[frame_name])
        self.current_frame += 1
        self.animation_job = self.root.after(
            delay, self._animate, loop, delay, on_complete
        )

    def _chat_is_open(self):
        return (
            self.chat_window is not None
            and self.chat_window.winfo_exists()
            and self.chat_window.state() != "withdrawn"
        )

    def _cancel_behavior(self):
        if self.behavior_job is not None:
            self.root.after_cancel(self.behavior_job)
            self.behavior_job = None

    def _stop_travel(self):
        if self.movement_job is not None:
            self.root.after_cancel(self.movement_job)
            self.movement_job = None
        self.movement_target_x = None
        self.movement_target_y = None
        self.travel_mode = None

    def _schedule_random_behavior(self, delay=None):
        if (
            self._chat_is_open()
            or self.drag_origin is not None
            or self.travel_mode is not None
        ):
            return
        self._cancel_behavior()
        if delay is None:
            delay = random.randint(9000, 16000)
        self.behavior_job = self.root.after(delay, self._run_random_behavior)

    def _run_random_behavior(self):
        self.behavior_job = None
        if self._chat_is_open() or self.drag_origin is not None:
            return
        if random.random() < 0.25:
            self._start_travel(random.choice(("walk", "run")))
            return

        animation = random.choice(AUTONOMOUS_ANIMATIONS)
        duration = ANIMATION_DURATIONS[animation]
        if duration is not None:
            variation = max(250, duration // 5)
            duration = random.randint(
                max(250, duration - variation), duration + variation
            )
        self._play_animation(
            animation,
            loop=animation in LOOPING_ANIMATIONS,
            duration=duration,
            on_complete=(
                None if animation == "sleep" else self._finish_behavior
            ),
        )

    def _start_travel(self, mode):
        self._cancel_behavior()
        self._stop_travel()
        max_x = max(0, self.root.winfo_screenwidth() - self.root.winfo_width())
        max_y = max(0, self.root.winfo_screenheight() - self.root.winfo_height())
        target_x = random.randint(0, max_x)
        target_y = random.randint(0, max_y)

        self.travel_mode = mode
        self.movement_target_x = target_x
        self.movement_target_y = target_y
        self._play_animation(mode, loop=True)
        self._move_step()

    def _move_step(self):
        if (
            self.travel_mode is None
            or self.movement_target_x is None
            or self.movement_target_y is None
        ):
            return

        step = 5 if self.travel_mode == "walk" else 12
        current_x = self.root.winfo_x()
        current_y = self.root.winfo_y()
        distance_x = self.movement_target_x - current_x
        distance_y = self.movement_target_y - current_y
        distance = (distance_x ** 2 + distance_y ** 2) ** 0.5
        if distance <= step:
            next_x = self.movement_target_x
            next_y = self.movement_target_y
        else:
            next_x = round(current_x + distance_x / distance * step)
            next_y = round(current_y + distance_y / distance * step)

        self.root.geometry(f"+{next_x}+{next_y}")
        if next_x == self.movement_target_x and next_y == self.movement_target_y:
            self.movement_job = None
            self.movement_target_x = None
            self.movement_target_y = None
            self.travel_mode = None
            self._finish_behavior()
            return

        delay = 35 if self.travel_mode == "walk" else 25
        self.movement_job = self.root.after(delay, self._move_step)

    def _finish_behavior(self):
        self._play_animation("idle", loop=True)
        self._schedule_random_behavior()

    def _react(self, mood="idle"):
        self._cancel_behavior()
        if mood in {"walk", "run", "fly"}:
            self._start_travel(mood)
            return
        self._stop_travel()
        if mood == "idle":
            self._play_animation("idle", loop=True)
            self._schedule_random_behavior()
            return
        if mood == "sleep":
            self._play_animation("sleep", loop=True)
            return
        self._play_animation(
            mood,
            loop=mood in LOOPING_ANIMATIONS,
            on_complete=self._finish_behavior,
        )

    def _greet(self):
        greeting = random.choice(LOCAL_RESPONSES["greetings"].replies)
        self._set_bubble(greeting)
        self._react("happy")

    # Chat window and conversation display
    def open_chat(self, preserve_reaction=False):
        if not preserve_reaction:
            self._greet()
        if self.chat_window is not None and self.chat_window.winfo_exists():
            self.chat_window.deiconify()
            self.chat_window.lift()
            if self.message_entry is not None:
                self.message_entry.focus_set()
            return

        chat_window = tk.Toplevel(self.root)
        self.chat_window = chat_window
        chat_window.title("Edgar's Assistant")
        chat_window.geometry("500x430")
        chat_window.minsize(360, 320)
        chat_window.configure(bg=COLORS["background"])
        chat_window.grid_columnconfigure(0, weight=1)
        chat_window.grid_rowconfigure(2, weight=1)
        chat_window.attributes("-topmost", self.always_on_top.get())
        chat_window.protocol("WM_DELETE_WINDOW", self._hide_chat)

        header = self._build_chat_header(chat_window)
        quick_actions = self._build_quick_actions(chat_window)
        conversation = self._build_conversation(chat_window)
        input_area = self._build_chat_input(chat_window)
        header.grid(row=0, column=0, sticky="ew")
        quick_actions.grid(row=1, column=0, sticky="ew")
        conversation.grid(
            row=2, column=0, sticky="nsew", padx=10, pady=(0, 8)
        )
        input_area.grid(row=3, column=0, sticky="ew")
        chat_window.update_idletasks()
        fixed_height = sum(
            widget.winfo_reqheight()
            for widget in (header, quick_actions, input_area)
        ) + 16
        chat_window.minsize(360, max(320, fixed_height))

        chat_window.lift()
        if self.message_entry is not None:
            self.message_entry.focus_set()

    def _build_chat_header(self, parent):
        header = tk.Frame(parent, bg=COLORS["panel"], padx=14, pady=10)
        title_block = tk.Frame(header, bg=COLORS["panel"])
        title_block.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_block,
            text="EDGAR",
            bg=COLORS["panel"],
            fg=COLORS["accent"],
            font=("Courier", 11, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_block,
            text="LOCAL ASSISTANT  ·  READY",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Courier", 8),
        ).pack(anchor="w", pady=(2, 0))
        tk.Button(
            header,
            text="Hide",
            command=self._hide_chat,
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            activebackground=COLORS["panel_light"],
            activeforeground=COLORS["text"],
            bd=0,
            font=("Courier", 12),
            cursor="hand2",
        ).pack(side="right")
        return header

    def _build_quick_actions(self, parent):
        quick_actions = tk.Frame(parent, bg=COLORS["background"], padx=12, pady=6)
        tools_menu = tk.Menu(
            quick_actions,
            tearoff=False,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_light"],
            activeforeground=COLORS["accent"],
            bd=0,
            font=("Courier", 9),
        )
        self.tools_menu = tools_menu
        tools_menu.add_command(
            label="Search files...",
            command=self._prompt_search,
        )
        tools_menu.add_command(
            label="Search the web...",
            command=self._prompt_web_search,
        )
        tools_menu.add_command(
            label="Open browser",
            command=lambda: self._submit_text("open browser"),
        )
        tools_menu.add_separator()
        tools_menu.add_command(
            label="Tell me the time",
            command=lambda: self._submit_text("time"),
        )
        tools_menu.add_command(
            label="Tell me today's date",
            command=lambda: self._submit_text("date"),
        )
        tools_menu.add_command(
            label="Show my notes",
            command=lambda: self._submit_text("show notes"),
        )
        tools_menu.add_command(
            label="Show my checklist",
            command=lambda: self._submit_text("show checklist"),
        )
        tools_menu.add_separator()
        conversation_menu = tk.Menu(
            tools_menu,
            tearoff=False,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_light"],
            activeforeground=COLORS["accent"],
            bd=0,
            font=("Courier", 9),
        )
        for label, prompt in (
            ("Tell me a joke", "tell me a joke"),
            ("Tell me a fun fact", "tell me a fun fact"),
            ("Cheer me up", "cheer me up"),
        ):
            conversation_menu.add_command(
                label=label,
                command=lambda text=prompt: self._submit_text(text),
            )
        tools_menu.add_cascade(
            label="Conversation",
            menu=conversation_menu,
        )
        tools_menu.add_separator()
        self.file_menu = self._build_file_menu(tools_menu)
        tools_menu.add_cascade(label="Files and windows", menu=self.file_menu)
        tools_menu.add_separator()
        tools_menu.add_command(
            label="Help and commands",
            command=lambda: self._submit_text("help"),
        )
        tools_button = tk.Button(
            quick_actions,
            text="Tools  ▾",
            command=lambda: self._show_tools_menu(tools_button),
            bg=COLORS["panel_light"],
            fg=COLORS["accent"],
            activebackground=COLORS["user_bubble"],
            activeforeground=COLORS["text"],
            bd=0,
            padx=12,
            pady=6,
            font=("Courier", 9, "bold"),
            cursor="hand2",
        )
        tools_button.pack(side="left")
        return quick_actions

    def _show_tools_menu(self, button):
        self.tools_menu.tk_popup(
            button.winfo_rootx(),
            button.winfo_rooty() + button.winfo_height(),
        )

    def _prompt_search(self):
        query = simpledialog.askstring(
            "Search your computer",
            "What file or application are you looking for?",
            parent=self.chat_window or self.root,
        )
        if query and query.strip():
            self._submit_text(f"search {query.strip()}")

    def _prompt_web_search(self):
        query = simpledialog.askstring(
            "Search the web",
            "What would you like to search for?",
            parent=self.chat_window or self.root,
        )
        if query and query.strip():
            self._submit_text(f"search the web for {query.strip()}")

    def _build_file_menu(self, parent):
        file_menu = tk.Menu(
            parent,
            tearoff=False,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_light"],
            activeforeground=COLORS["accent"],
            bd=0,
            font=("Courier", 9),
        )
        file_menu.add_command(
            label="Open document...",
            command=lambda: self._handle_file_menu_action("open"),
        )
        file_menu.add_command(
            label="Save current document",
            command=lambda: self._handle_file_menu_action("save"),
        )
        file_menu.add_command(
            label="Close current document",
            command=lambda: self._handle_file_menu_action("close_document"),
        )
        file_menu.add_command(
            label="Close current window",
            command=lambda: self._handle_file_menu_action("close_window"),
        )
        file_menu.add_command(
            label="Close current application",
            command=lambda: self._handle_file_menu_action("close_application"),
        )
        file_menu.add_separator()
        self.window_menu = tk.Menu(
            file_menu,
            tearoff=False,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            activebackground=COLORS["panel_light"],
            activeforeground=COLORS["accent"],
            bd=0,
            font=("Courier", 9),
        )
        file_menu.add_cascade(label="Current windows", menu=self.window_menu)
        file_menu.configure(postcommand=self._refresh_window_menu)
        return file_menu

    def _list_control_windows(self):
        if os.name != "nt":
            return []

        user32 = ctypes.windll.user32
        windows = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def collect_window(hwnd, _):
            hwnd = wintypes.HWND(hwnd)
            if not user32.IsWindowVisible(hwnd):
                return True
            process_id = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
            if process_id.value == os.getpid():
                return True
            title_length = user32.GetWindowTextLengthW(hwnd)
            if title_length <= 0:
                return True
            title = ctypes.create_unicode_buffer(title_length + 1)
            user32.GetWindowTextW(hwnd, title, len(title))
            windows.append((hwnd.value, title.value))
            return True

        user32.EnumWindows(collect_window, 0)
        return windows

    def _refresh_window_menu(self):
        self.window_menu.delete(0, "end")
        windows = self._list_control_windows()
        if not windows:
            self.window_menu.add_command(
                label="No other open windows", state="disabled"
            )
            return
        for hwnd, title in windows:
            prefix = "✓ " if hwnd == self.control_window else ""
            self.window_menu.add_command(
                label=prefix + title,
                command=lambda selected=hwnd: self._select_control_window(selected),
            )

    def _select_control_window(self, hwnd):
        self.control_window = hwnd
        windows = dict(self._list_control_windows())
        title = windows.get(hwnd, "selected window")
        self._add_message(
            f"All right, I've selected {title}. Try not to change your mind.",
            is_user=False,
        )

    def _get_control_window(self):
        if os.name != "nt":
            return None
        user32 = ctypes.windll.user32
        hwnd = wintypes.HWND(self.control_window or 0)
        if self.control_window and user32.IsWindow(hwnd):
            title_length = user32.GetWindowTextLengthW(hwnd)
            title = ctypes.create_unicode_buffer(title_length + 1)
            user32.GetWindowTextW(hwnd, title, len(title))
            return self.control_window, title.value or "selected window"
        self.control_window = None
        windows = self._list_control_windows()
        return windows[0] if windows else None

    def _open_document(self):
        path = filedialog.askopenfilename(
            title="Open document",
            filetypes=(
                ("Documents", "*.doc *.docx *.odt *.pdf *.rtf *.txt"),
                ("All files", "*.*"),
            ),
            parent=self.chat_window,
        )
        if not path:
            return ("No document selected. Changed your mind? Fair enough.", "curious")
        try:
            os.startfile(path)
        except OSError as error:
            return (
                f"I couldn't open “{path}”: {error}. It has declined to "
                "cooperate.",
                "confused",
            )
        return (
            f"I'm opening {Path(path).name}. I'll try not to lose it for you.",
            "happy",
        )

    def _activate_control_window(
        self,
    ) -> tuple[
        Optional[tuple[int, str]], Optional[tuple[str, str]]
    ]:
        target = self._get_control_window()
        if target is None:
            return (
                None,
                (
                    "I couldn't find another open window. Choose one from "
                    "Tools > Files and windows.",
                    "confused",
                ),
            )
        hwnd, title = target
        user32 = ctypes.windll.user32
        native_hwnd = wintypes.HWND(hwnd)
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.ShowWindow(native_hwnd, 9)
        user32.SetForegroundWindow(native_hwnd)
        foreground = user32.GetForegroundWindow()
        foreground_value = (
            foreground.value if hasattr(foreground, "value") else foreground
        )
        if foreground_value != hwnd:
            return None, (
                f"I couldn't focus {title}; no command was sent.",
                "confused",
            )
        return (hwnd, title), None

    def _send_document_shortcut(self, virtual_key, action) -> tuple[str, str]:
        if os.name != "nt":
            return (
                "Window controls only work on Windows. The OS is being "
                "uncooperative.",
                "confused",
            )
        target, error = self._activate_control_window()
        if error is not None:
            return error
        if target is None:
            return (
                "I couldn't choose a window. Select one under Tools > "
                "Files and windows, then try again.",
                "confused",
            )
        _hwnd, title = target
        user32 = ctypes.windll.user32
        control_key = 0x11
        key_up = 0x0002
        user32.keybd_event(control_key, 0, 0, 0)
        try:
            user32.keybd_event(virtual_key, 0, 0, 0)
            user32.keybd_event(virtual_key, 0, key_up, 0)
        finally:
            user32.keybd_event(control_key, 0, key_up, 0)
        return (
            f"I sent Ctrl+{chr(virtual_key)} to {title} to {action}. "
            "The application may still ask for confirmation, naturally.",
            "happy",
        )

    def _close_control_window(self, description):
        if os.name != "nt":
            return (
                "Window controls only work on Windows. A rare limitation "
                "even I can't fix.",
                "confused",
            )
        target = self._get_control_window()
        if target is None:
            return (
                "I couldn't find another open window. Choose one from "
                "Tools > Files and windows.",
                "confused",
            )
        hwnd, title = target
        if not ctypes.windll.user32.PostMessageW(
            wintypes.HWND(hwnd), 0x0010, 0, 0
        ):
            error = ctypes.WinError()
            return (
                f"I couldn't close {title}: {error}. It seems to have other plans.",
                "confused",
            )
        return (
            f"Asked {title} to close {description}. Let's see if it listens.",
            "happy",
        )

    def _save_current_document(self):
        return self._send_document_shortcut(ord("S"), "save")

    def _close_current_document(self):
        return self._send_document_shortcut(ord("W"), "close")

    def _close_current_window(self):
        return self._close_control_window("the current window")

    def _close_current_application(self):
        return self._close_control_window("the current application window")

    def _handle_file_menu_action(self, action):
        response = {
            "open": self._open_document,
            "save": self._save_current_document,
            "close_document": self._close_current_document,
            "close_window": self._close_current_window,
            "close_application": self._close_current_application,
        }[action]()
        self._add_message(response[0], is_user=False)
        self._set_bubble(response[0])
        self._react(response[1])

    def _build_conversation(self, parent):
        conversation = tk.Frame(parent, bg=COLORS["background"])
        messages_canvas = tk.Canvas(
            conversation, bg=COLORS["background"], highlightthickness=0
        )
        self.messages_canvas = messages_canvas
        scrollbar = tk.Scrollbar(
            conversation,
            command=messages_canvas.yview,
            width=14,
            bg=COLORS["panel"],
            troughcolor=COLORS["panel_light"],
            activebackground=COLORS["accent"],
            highlightthickness=0,
            bd=0,
        )
        messages_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        messages_canvas.pack(side="left", fill="both", expand=True)
        messages_frame = tk.Frame(messages_canvas, bg=COLORS["background"])
        self.messages_frame = messages_frame
        self.messages_window = messages_canvas.create_window(
            (0, 0), window=messages_frame, anchor="nw"
        )
        messages_frame.bind("<Configure>", self._update_scroll_region)
        messages_canvas.bind("<Configure>", self._resize_messages)
        self._bind_chat_scroll(conversation)
        self._add_message(
            "Hi, I'm Edgar. I can help with a few things while we're offline. "
            "Try a command or open Tools above; miracles remain out of scope.",
            is_user=False,
        )
        return conversation

    def _build_chat_input(self, parent):
        input_area = tk.Frame(parent, bg=COLORS["panel"], padx=12, pady=10)
        input_area.grid_columnconfigure(0, weight=1)
        input_row = tk.Frame(input_area, bg=COLORS["panel"])
        input_row.pack(fill="x")
        self.message_entry = tk.Entry(
            input_row,
            bg=COLORS["panel_light"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            font=("Courier", 10),
        )
        self.message_entry.pack(
            side="left", fill="x", expand=True, ipady=9, padx=(0, 8)
        )
        self.message_entry.bind("<Return>", self._on_return)
        tk.Button(
            input_row,
            text="Send",
            command=lambda: self._submit_text(),
            bg=COLORS["accent"],
            fg=COLORS["background"],
            activebackground="#e7c96f",
            activeforeground=COLORS["background"],
            bd=0,
            padx=14,
            pady=8,
            font=("Courier", 9, "bold"),
            cursor="hand2",
        ).pack(side="right")
        tk.Label(
            input_area,
            text='Try "hello", "what can you do?", or "set a timer for 5 minutes".',
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            font=("Courier", 8),
        ).pack(anchor="w", pady=(8, 0))
        return input_area

    def _update_scroll_region(self, _event):
        if self.messages_canvas is not None:
            was_at_bottom = self.messages_canvas.yview()[1] >= 0.999
            self.messages_canvas.configure(
                scrollregion=self.messages_canvas.bbox("all")
            )
            if was_at_bottom:
                self.messages_canvas.yview_moveto(1)

    def _resize_messages(self, event):
        if self.messages_canvas is not None:
            self.messages_canvas.itemconfigure(
                self.messages_window, width=event.width
            )

    def _bind_chat_scroll(self, widget):
        bindtags = widget.bindtags()
        if self.chat_scroll_tag not in bindtags:
            widget.bindtags((self.chat_scroll_tag,) + bindtags)
        for child in widget.winfo_children():
            self._bind_chat_scroll(child)

    def _on_chat_mousewheel(self, event):
        if self.messages_canvas is None:
            return
        if event.num == 4:
            units = -3
        elif event.num == 5:
            units = 3
        else:
            units = -int(event.delta / 120) * 3
            if units == 0 and event.delta:
                units = -1 if event.delta > 0 else 1
        self.messages_canvas.yview_scroll(units, "units")
        return "break"

    def _add_message(self, text, is_user):
        if (
            self.messages_frame is None
            or self.chat_window is None
            or not self.chat_window.winfo_exists()
        ):
            return

        row = tk.Frame(self.messages_frame, bg=COLORS["background"])
        row.pack(fill="x", padx=8, pady=4)
        has_access_errors = (
            not is_user and ACCESS_ERRORS_MARKER in text
        )
        if not is_user and has_access_errors:
            message_text, _, error_text = text.partition(ACCESS_ERRORS_MARKER)
            bubble = tk.Frame(row, bg=COLORS["assistant_bubble"])
            bubble.pack(side="left", anchor="w")
            for line in message_text.splitlines():
                tk.Label(
                    bubble,
                    text=line,
                    justify="left",
                    anchor="w",
                    wraplength=275,
                    bg=COLORS["assistant_bubble"],
                    fg=COLORS["text"],
                    padx=11,
                    pady=4,
                    font=("Courier", 9),
                ).pack(fill="x")
            if has_access_errors:
                self._add_access_error_list(bubble, error_text.splitlines())
            self._bind_chat_scroll(row)
            return

        bubble = tk.Label(
            row,
            text=text,
            justify="left",
            wraplength=275,
            bg=COLORS["user_bubble"] if is_user else COLORS["assistant_bubble"],
            fg=COLORS["text"],
            padx=11,
            pady=8,
            font=("Courier", 9),
        )
        bubble.pack(side="right" if is_user else "left", anchor="e" if is_user else "w")
        bubble.bind(
            "<Configure>",
            lambda event: event.widget.configure(
                wraplength=max(160, min(275, event.width))
            ),
        )
        self._bind_chat_scroll(row)

    def _add_search_result_list(self, parent, context):
        results_frame = tk.Frame(parent, bg=COLORS["assistant_bubble"])
        results_frame.pack(fill="x", padx=8, pady=(0, 4))
        results_frame.grid_columnconfigure(0, weight=1)
        results_frame.grid_rowconfigure(0, weight=1)

        results = tk.Text(
            results_frame,
            width=38,
            height=8,
            wrap="none",
            bg=COLORS["assistant_bubble"],
            fg=COLORS["text"],
            insertwidth=0,
            relief="flat",
            bd=0,
            font=("Courier", 9),
            cursor="xterm",
        )
        vertical_scrollbar = tk.Scrollbar(
            results_frame,
            orient="vertical",
            command=results.yview,
            width=12,
        )
        horizontal_scrollbar = tk.Scrollbar(
            results_frame,
            orient="horizontal",
            command=results.xview,
        )
        results.configure(
            xscrollcommand=horizontal_scrollbar.set,
            yscrollcommand=vertical_scrollbar.set,
        )
        results.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        results.configure(state="normal")
        results.tag_configure(
            "file_path",
            foreground=COLORS["accent"],
            underline=True,
        )

        def open_result(event):
            line_number = int(
                event.widget.index(f"@{event.x},{event.y}").split(".", 1)[0]
            )
            paths = context["paths"]
            if 1 <= line_number <= len(paths):
                self._open_file_link(Path(paths[line_number - 1]))
            return "break"

        def copy_selection():
            try:
                selected_text = results.get("sel.first", "sel.last")
            except tk.TclError:
                return
            results.clipboard_clear()
            results.clipboard_append(selected_text)

        def select_all(_event=None):
            results.tag_add("sel", "1.0", "end-1c")
            return "break"

        def prevent_edit(event):
            if event.state & 0x4:
                if event.keysym.lower() == "c":
                    copy_selection()
                    return "break"
                if event.keysym.lower() == "a":
                    return select_all()
            if event.keysym in {
                "Left",
                "Right",
                "Up",
                "Down",
                "Home",
                "End",
                "Prior",
                "Next",
                "Shift_L",
                "Shift_R",
                "Control_L",
                "Control_R",
                "Alt_L",
                "Alt_R",
            }:
                return None
            return "break"

        context_menu = tk.Menu(results, tearoff=False)
        context_menu.add_command(label="Copy", command=copy_selection)
        context_menu.add_command(label="Select all", command=select_all)

        def show_context_menu(event):
            context_menu.tk_popup(event.x_root, event.y_root)
            context_menu.grab_release()
            return "break"

        results.bind("<KeyPress>", prevent_edit)
        results.bind("<<Paste>>", lambda _event: "break")
        results.bind("<<Cut>>", lambda _event: "break")
        results.bind("<Button-2>", lambda _event: "break")
        results.bind("<Button-3>", show_context_menu)
        results.tag_bind("file_path", "<Double-Button-1>", open_result)
        results.bind("<MouseWheel>", self._on_search_results_mousewheel)
        results.bind("<Button-4>", self._on_search_results_mousewheel)
        results.bind("<Button-5>", self._on_search_results_mousewheel)
        self._bind_chat_scroll(results_frame)
        bindtags = results.bindtags()
        results.bindtags((bindtags[1], bindtags[0]) + bindtags[2:])
        return results

    @staticmethod
    def _on_search_results_mousewheel(event):
        if event.num == 4:
            units = -3
        elif event.num == 5:
            units = 3
        else:
            units = -int(event.delta / 120) * 3
            if units == 0 and event.delta:
                units = -1 if event.delta > 0 else 1
        event.widget.yview_scroll(units, "units")
        return "break"

    def _add_access_error_list(self, parent, errors):
        if not errors:
            return None, None, None

        details = tk.Frame(parent, bg=COLORS["assistant_bubble"])

        def add_unrendered_errors():
            for error in errors[len(details.winfo_children()):]:
                tk.Label(
                    details,
                    text=error,
                    justify="left",
                    anchor="w",
                    wraplength=250,
                    bg=COLORS["assistant_bubble"],
                    fg=COLORS["muted"],
                    padx=18,
                    pady=3,
                    font=("Courier", 8),
                ).pack(fill="x")
            self._bind_chat_scroll(details)

        def toggle_details():
            if details.winfo_manager():
                details.pack_forget()
                toggle_button.configure(
                    text=f"Access errors ({len(errors)})  ▸"
                )
            else:
                add_unrendered_errors()
                details.pack(fill="x")
                toggle_button.configure(
                    text=f"Access errors ({len(errors)})  ▾"
                )

        toggle_button = tk.Button(
            parent,
            text=f"Access errors ({len(errors)})  ▸",
            command=toggle_details,
            anchor="w",
            bg=COLORS["panel_light"],
            fg=COLORS["muted"],
            activebackground=COLORS["user_bubble"],
            activeforeground=COLORS["text"],
            bd=0,
            padx=11,
            pady=4,
            font=("Courier", 8),
            cursor="hand2",
        )
        toggle_button.pack(fill="x")
        return toggle_button, details, add_unrendered_errors

    def _hide_chat(self):
        if self.chat_window is not None and self.chat_window.winfo_exists():
            self.chat_window.withdraw()
            self._schedule_random_behavior()

    # Local assistant and note storage
    def _on_return(self, _event):
        self._submit_text()
        return "break"

    @staticmethod
    def _desktop_directories():
        candidates = [Path.home() / "Desktop"]
        errors = []
        if os.name == "nt":
            shell32 = ctypes.windll.shell32
            for csidl, label in (
                (0x0010, "user Desktop"),
                (0x0019, "public Desktop"),
            ):
                folder = ctypes.create_unicode_buffer(260)
                try:
                    result = shell32.SHGetFolderPathW(
                        None, csidl, None, 0, folder
                    )
                except (AttributeError, OSError, ctypes.ArgumentError) as error:
                    errors.append(f"Couldn't locate the {label}: {error}")
                else:
                    if result == 0 and folder.value:
                        candidates.append(Path(folder.value))
                    elif result != 0:
                        errors.append(
                            f"Windows couldn't locate the {label} "
                            f"(error {result})."
                        )

            for variable in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
                one_drive = os.environ.get(variable)
                if one_drive:
                    candidates.append(Path(one_drive) / "Desktop")
            public_directory = os.environ.get("PUBLIC")
            if public_directory:
                candidates.append(Path(public_directory) / "Desktop")

        directories = []
        seen = set()
        for candidate in candidates:
            try:
                candidate_stat = candidate.stat()
            except FileNotFoundError:
                continue
            except OSError as error:
                errors.append(f"Couldn't check '{candidate}': {error}")
                continue
            if not stat.S_ISDIR(candidate_stat.st_mode):
                continue
            key = os.path.normcase(os.path.abspath(os.fspath(candidate)))
            if key not in seen:
                directories.append(candidate)
                seen.add(key)
        return directories, errors

    def _find_desktop_matches(self, requested_name):
        requested_path = Path(requested_name)
        if requested_path.is_absolute() or requested_path.name != requested_name:
            return [], []

        requested_key = requested_path.name.casefold()
        directories, errors = self._desktop_directories()
        matches = []
        for directory in directories:
            try:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        try:
                            if not (entry.is_file() or entry.is_dir()):
                                continue
                        except OSError as error:
                            errors.append(f"Couldn't check '{entry.path}': {error}")
                            continue
                        item = Path(entry.path)
                        if (
                            entry.name.casefold() == requested_key
                            or item.stem.casefold() == requested_key
                        ):
                            matches.append(item)
            except OSError as error:
                errors.append(f"Couldn't search '{directory}': {error}")

        exact_matches = [
            item for item in matches if item.name.casefold() == requested_key
        ]
        if exact_matches:
            matches = exact_matches
        unique_matches = {
            os.path.normcase(os.path.abspath(os.fspath(item))): item
            for item in matches
        }
        return sorted(
            unique_matches.values(),
            key=lambda item: (item.name.casefold(), str(item).casefold()),
        ), errors

    def _submit_text(self, text=None):
        entry = self.message_entry
        if text is None:
            if entry is None:
                return
            text = entry.get()
        text = text.strip()
        if not text:
            return
        if entry is not None:
            entry.delete(0, "end")
        self._add_message(text, is_user=True)
        window_response = self._respond_to_window_command(text)
        if window_response is not None:
            self._add_message(window_response[0], is_user=False)
            self._set_bubble(window_response[0])
            self._react(window_response[1])
            return
        web_query = self._parse_web_search_command(text)
        if web_query is not None:
            if not web_query:
                reply = "What should I search for? I haven't mastered guessing yet."
                self._add_message(reply, is_user=False)
                self._set_bubble(reply)
                self._react("curious")
            else:
                reply, mood = self._search_web(web_query)
                self._add_message(reply, is_user=False)
                self._set_bubble(reply)
                self._react(mood)
            return
        search_request = self._parse_search_command(text)
        if search_request is not None:
            query, roots = search_request
            if not query:
                reply = (
                    "What file should I look for? Try “search report”; "
                    "crystal balls aren't indexed."
                )
                self._add_message(reply, is_user=False)
                if not self.search_in_progress:
                    self._set_bubble(reply)
                    self._react("curious")
            elif self.search_in_progress:
                self._add_message(
                    "I'm still searching. One mystery at a time, please.",
                    is_user=False,
                )
            else:
                self._start_file_search(query, roots)
            return

        application_response = self._respond_to_application_command(text)
        if application_response is not None:
            self._add_message(application_response[0], is_user=False)
            self._set_bubble(application_response[0])
            self._react(application_response[1])
            return

        open_match = re.match(r"^\s*open\s+(.+?)\s*$", text, re.IGNORECASE)
        if open_match is not None:
            requested_path = open_match.group(1).strip().strip('"')
            path = Path(requested_path).expanduser()
            if not path.is_absolute() and path.name == requested_path:
                desktop_matches, desktop_errors = self._find_desktop_matches(
                    requested_path
                )
                if len(desktop_matches) == 1:
                    reply, mood = self._open_file_path(desktop_matches[0])
                    self._add_message(reply, is_user=False)
                    self._set_bubble(reply)
                    self._react(mood)
                    return
                if len(desktop_matches) > 1:
                    matching_names = ", ".join(
                        f"“{item.name}”" for item in desktop_matches
                    )
                    reply = (
                        f"I found several Desktop matches for “{requested_path}”: "
                        f"{matching_names}. Which one did you mean? I'm not "
                        "choosing at random."
                    )
                    self._add_message(reply, is_user=False)
                    self._set_bubble(reply)
                    self._react("confused")
                    return
                if desktop_errors:
                    self._add_message(
                        "I couldn't check the Desktop ("
                        + "; ".join(desktop_errors)
                        + "). I'll search elsewhere.",
                        is_user=False,
                    )
            if (
                not path.is_absolute()
                and path.name == requested_path
                and not (APP_DIR / path).is_file()
                and not (Path.home() / path).is_file()
            ):
                if self.search_in_progress:
                    self._add_message(
                        "I'm still searching. One mystery at a time, please.",
                        is_user=False,
                    )
                else:
                    self._start_file_search(
                        requested_path,
                        roots=None,
                        exact_name=True,
                        open_requested=True,
                    )
                return

        reply, mood = self._respond(text)
        self._add_message(reply, is_user=False)
        if not self.search_in_progress:
            if self._normalize_text(text) not in HELP_COMMANDS:
                self._set_bubble(reply)
            self._react(mood)

    def _read_notes(self):
        if not NOTES_FILE.exists():
            return []
        notes = json.loads(NOTES_FILE.read_text(encoding="utf-8"))
        if not isinstance(notes, list) or not all(
            isinstance(note, str) for note in notes
        ):
            raise ValueError("the notes file does not contain a list of text notes")
        return notes

    def _save_notes(self, notes):
        NOTES_FILE.write_text(
            json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _read_checklist(self):
        if not CHECKLIST_FILE.exists():
            return []
        items = json.loads(CHECKLIST_FILE.read_text(encoding="utf-8"))
        if not isinstance(items, list) or not all(
            isinstance(item, str) for item in items
        ):
            raise ValueError(
                "the checklist file does not contain a list of text items"
            )
        return items

    def _save_checklist(self, items):
        CHECKLIST_FILE.write_text(
            json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @staticmethod
    def _parse_web_search_command(text):
        stripped = text.strip()
        for prefix in WEB_SEARCH_PREFIXES:
            match = re.match(
                rf"^(?:please\s+|edgar\s+)?{prefix}\b(?:\s+(.*?))?\s*[.!?]*$",
                stripped,
                re.IGNORECASE,
            )
            if match is not None:
                return (match.group(1) or "").strip()
        return None

    @staticmethod
    def _parse_search_command(text):
        match = re.match(
            r"^\s*search(?:\s+for)?(?:\s+(.+?))?\s*$", text, re.IGNORECASE
        )
        if match is None:
            return None

        query = (match.group(1) or "").strip()
        roots = None
        folder_match = re.match(r"^(.*?)\s+in\s+(.+)$", query, re.IGNORECASE)
        if folder_match is not None:
            folder_text = folder_match.group(2).strip().strip('"')
            folder = Path(folder_text).expanduser()
            if folder.is_absolute() or "\\" in folder_text or "/" in folder_text:
                query = folder_match.group(1).strip()
                if not folder.is_absolute():
                    folder = Path.home() / folder
                roots = [folder]
        return query, roots

    @staticmethod
    def _search_web(query):
        search_url = (
            "https://www.google.com/search?q="
            + urllib.parse.quote_plus(query)
        )
        try:
            opened = webbrowser.open(search_url, new=2)
        except (OSError, webbrowser.Error) as error:
            return (
                f"I couldn't open your default browser: {error}. It seems "
                "reluctant.",
                "confused",
            )
        if not opened:
            return (
                "I couldn't open a browser window. Check your default browser "
                "settings and try again; it may need a nudge.",
                "confused",
            )
        return (
            f"I've opened Google results for “{query}” in your default browser. "
            "Google Chrome, if that's what you chose.",
            "happy",
        )

    @staticmethod
    def _available_search_roots():
        if os.name != "nt":
            return [Path("/")], []

        try:
            drive_mask = ctypes.windll.kernel32.GetLogicalDrives()
        except (AttributeError, OSError) as error:
            return [Path.home()], [f"Couldn't list available drives: {error}"]

        roots = [
            Path(f"{chr(ord('A') + index)}:\\")
            for index in range(26)
            if drive_mask & (1 << index)
        ]
        if not roots:
            return [Path.home()], ["Windows did not report any available drives."]
        return roots, []

    def _run_file_search(
        self,
        query,
        roots,
        exact_name,
        open_requested,
        generation,
        after_id,
        result_queue,
    ):
        root = roots[0] if roots else None
        matches, next_after_id, has_more, indexing, errors = self.file_index.search(
            query,
            exact_name=exact_name,
            root=root,
            after_id=after_id,
        )
        result_queue.put(
            (
                generation,
                query,
                matches,
                next_after_id,
                has_more,
                errors,
                open_requested,
                indexing,
            )
        )

    def _start_file_search(
        self, query, roots, exact_name=False, open_requested=False
    ):
        self.search_generation += 1
        generation = self.search_generation
        if self.search_index_job is not None:
            self.root.after_cancel(self.search_index_job)
            self.search_index_job = None
        self.active_search = {
            "generation": generation,
            "query": query,
            "roots": roots,
            "exact_name": exact_name,
            "open_requested": open_requested,
            "cursor": 0,
            "has_more": False,
            "indexing": True,
            "page_in_progress": False,
            "paths": [],
            "seen_paths": set(),
            "announced_results": False,
            "errors": [],
            "heading_label": None,
            "status_label": None,
            "results_widget": None,
            "load_button": None,
            "bubble": None,
            "error_button": None,
            "error_details": None,
            "error_updater": None,
        }
        self.search_in_progress = True
        self.search_phase = 0
        self._cancel_behavior()
        self._stop_travel()
        self._play_animation("think", loop=True)
        self._set_bubble("Looking now. This may take a moment.")
        self.search_progress_job = self.root.after(
            450, self._update_search_progress
        )

        worker = threading.Thread(
            target=self._run_file_search,
            args=(
                query,
                roots,
                exact_name,
                open_requested,
                generation,
                0,
                self.search_queue,
            ),
            name="EdgarFileSearch",
            daemon=True,
        )
        try:
            worker.start()
        except RuntimeError as error:
            self.search_queue.put(
                (
                    generation,
                    query,
                    [],
                    0,
                    False,
                    [f"Search couldn't be started: {error}"],
                    open_requested,
                    self.file_index.status()[0],
                )
            )

    def _update_search_progress(self):
        if not self.search_in_progress:
            self.search_progress_job = None
            return

        self.search_phase = self.search_phase % 3 + 1
        self._set_bubble("Still looking" + "." * self.search_phase)
        try:
            result = self.search_queue.get_nowait()
        except queue.Empty:
            self.search_progress_job = self.root.after(
                450, self._update_search_progress
            )
            return

        if result[0] != self.search_generation:
            self.search_progress_job = self.root.after(
                100, self._update_search_progress
            )
            return

        self.search_in_progress = False
        self.search_progress_job = None
        self._finish_file_search(result, initial=True)

    def _finish_file_search(self, result, initial=False):
        (
            generation,
            query,
            rows,
            next_after_id,
            has_more,
            errors,
            open_requested,
            indexing,
        ) = result
        context = self.active_search
        if context is None or generation != self.search_generation:
            return

        context["page_in_progress"] = False
        page_paths = [path for _row_id, path in rows]
        if (
            open_requested
            and not indexing
            and not has_more
            and len(context["paths"]) + len(page_paths) == 1
        ):
            path = page_paths[0] if page_paths else context["paths"][0]
            self.active_search = None
            reply, mood = self._open_file_path(Path(path))
            self._add_message(reply, is_user=False)
            self._set_bubble(
                "I found it. How unusual." if mood == "happy" else reply
            )
            self._react(mood)
            return

        context["cursor"] = next_after_id
        context["has_more"] = has_more
        context["indexing"] = indexing
        for error in errors:
            if error not in context["errors"]:
                context["errors"].append(error)

        if context["heading_label"] is None:
            if not page_paths and not indexing and not context["errors"]:
                self.active_search = None
                self._add_message(
                    self._format_search_results(query, []),
                    is_user=False,
                )
                if initial:
                    self._set_bubble("No matches. They may be hiding.")
                    self._react("curious")
                return
            self._add_file_search_results(context)

        self._append_search_paths(context, rows)
        self._update_search_result_status(context)

        if initial:
            if context["paths"]:
                context["announced_results"] = True
                self._set_bubble("I found some results. How unusual.")
                self._react("happy")
            elif indexing:
                self._set_bubble("Still looking. This may take a moment.")
                self._play_animation("think", loop=True)
            elif context["errors"]:
                self._set_bubble(
                    "I finished searching; some places were off-limits."
                )
                self._react("confused")
        elif context["paths"] and not context["announced_results"]:
            context["announced_results"] = True
            self._set_bubble("I found some results. How unusual.")
            self._react("happy")
        elif not indexing and not context["paths"]:
            if context["errors"]:
                self._set_bubble(
                    "I finished searching; some places were off-limits."
                )
                self._react("confused")
            else:
                self._set_bubble("No matches. They may be hiding.")
                self._react("curious")
        if indexing and not has_more:
            self._schedule_search_index_check()

    def _start_search_page(self, context):
        if (
            context is not self.active_search
            or context["page_in_progress"]
        ):
            return
        context["page_in_progress"] = True
        self._update_search_result_status(context)
        worker = threading.Thread(
            target=self._run_file_search,
            args=(
                context["query"],
                context["roots"],
                context["exact_name"],
                context["open_requested"],
                context["generation"],
                context["cursor"],
                self.search_page_queue,
            ),
            name="EdgarFileSearchPage",
            daemon=True,
        )
        try:
            worker.start()
        except RuntimeError as error:
            self.search_page_queue.put(
                (
                    context["generation"],
                    context["query"],
                    [],
                    context["cursor"],
                    False,
                    [f"Search couldn't be started: {error}"],
                    context["open_requested"],
                    self.file_index.status()[0],
                )
            )
        if self.search_page_job is None:
            self.search_page_job = self.root.after(
                100, self._poll_search_page
            )

    def _load_more_search_results(self, context):
        self._start_search_page(context)

    def _poll_search_page(self):
        try:
            result = self.search_page_queue.get_nowait()
        except queue.Empty:
            self.search_page_job = self.root.after(
                100, self._poll_search_page
            )
            return
        self.search_page_job = None
        if result[0] == self.search_generation:
            self._finish_file_search(result)
        context = self.active_search
        if context is not None and context["page_in_progress"]:
            self.search_page_job = self.root.after(
                100, self._poll_search_page
            )

    def _schedule_search_index_check(self):
        if self.search_index_job is None and self.active_search is not None:
            self.search_index_job = self.root.after(
                500, self._check_search_index
            )

    def _check_search_index(self):
        self.search_index_job = None
        context = self.active_search
        if context is None:
            return

        indexing, current_errors = self.file_index.status()
        for error in current_errors:
            if error not in context["errors"]:
                context["errors"].append(error)
        context["indexing"] = indexing
        if (
            not context["page_in_progress"]
            and not context["has_more"]
            and self.file_index.index_changed.is_set()
        ):
            self.file_index.index_changed.clear()
            self._start_search_page(context)
            return

        self._update_search_result_status(context)
        if indexing and not context["has_more"]:
            self._schedule_search_index_check()

    def _append_search_paths(self, context, rows):
        new_paths = []
        for _row_id, path in rows:
            if path not in context["seen_paths"]:
                context["seen_paths"].add(path)
                new_paths.append(path)
        if not new_paths or context["results_widget"] is None:
            return

        results = context["results_widget"]
        previous_count = len(context["paths"])
        was_at_bottom = (
            previous_count > 0 and results.yview()[1] >= 0.999
        )
        selection = results.tag_ranges("sel")
        if previous_count:
            results.insert("end-1c", "\n" + "\n".join(new_paths))
        else:
            results.insert("1.0", "\n".join(new_paths))
        start_line = previous_count + 1
        end_line = previous_count + len(new_paths)
        results.tag_add(
            "file_path", f"{start_line}.0", f"{end_line}.end"
        )
        if selection:
            results.tag_add("sel", *selection)
        if was_at_bottom:
            results.yview_moveto(1)
        context["paths"].extend(new_paths)

    def _add_file_search_results(self, context):
        if (
            self.messages_frame is None
            or self.chat_window is None
            or not self.chat_window.winfo_exists()
        ):
            return

        row = tk.Frame(self.messages_frame, bg=COLORS["background"])
        row.pack(fill="x", padx=8, pady=4)
        bubble = tk.Frame(row, bg=COLORS["assistant_bubble"])
        bubble.pack(side="left", anchor="w")
        context["bubble"] = bubble
        context["heading_label"] = tk.Label(
            bubble,
            text="",
            justify="left",
            anchor="w",
            wraplength=275,
            bg=COLORS["assistant_bubble"],
            fg=COLORS["text"],
            padx=11,
            pady=4,
            font=("Courier", 9),
        )
        context["heading_label"].pack(fill="x")
        context["results_widget"] = self._add_search_result_list(
            bubble, context
        )
        context["status_label"] = tk.Label(
            bubble,
            text="",
            justify="left",
            anchor="w",
            wraplength=275,
            bg=COLORS["assistant_bubble"],
            fg=COLORS["text"],
            padx=11,
            pady=4,
            font=("Courier", 9),
        )
        context["status_label"].pack(fill="x")
        context["load_button"] = tk.Button(
            bubble,
            text="Load more results",
            command=lambda: self._load_more_search_results(context),
            bg=COLORS["panel_light"],
            fg=COLORS["text"],
            activebackground=COLORS["user_bubble"],
            activeforeground=COLORS["text"],
            bd=0,
            padx=8,
            pady=4,
            font=("Courier", 8),
            cursor="hand2",
        )
        if context["errors"]:
            (
                context["error_button"],
                context["error_details"],
                context["error_updater"],
            ) = self._add_access_error_list(bubble, context["errors"])
        self._bind_chat_scroll(row)
        self._update_search_result_status(context)

    def _update_search_result_status(self, context):
        if context.get("heading_label") is None:
            return
        result_count = len(context["paths"])
        if result_count:
            count_text = f"{result_count}{'+' if context['has_more'] or context['indexing'] else ''}"
            heading = f"{count_text} result(s) for “{context['query']}”"
        elif context["indexing"]:
            heading = f"Searching for “{context['query']}”…"
        else:
            heading = f"No matches for “{context['query']}”."
        context["heading_label"].configure(text=heading)
        if context["has_more"]:
            status = "More results are available; load the next page."
        elif context["indexing"]:
            status = "Scanning continues; new matches update automatically."
        else:
            status = "Search complete."
        context["status_label"].configure(
            text=(
                f"{status} Double-click a result to open it; "
                "select text to copy."
            )
        )
        if context["errors"] and context["bubble"] is not None:
            if context["error_button"] is None:
                (
                    context["error_button"],
                    context["error_details"],
                    context["error_updater"],
                ) = self._add_access_error_list(
                    context["bubble"], context["errors"]
                )
            else:
                expanded = bool(context["error_details"].winfo_manager())
                if expanded:
                    context["error_updater"]()
                arrow = "▾" if expanded else "▸"
                context["error_button"].configure(
                    text=f"Access errors ({len(context['errors'])})  {arrow}"
                )
        load_button = context["load_button"]
        if context["has_more"]:
            if not load_button.winfo_manager():
                load_button.pack(fill="x", padx=8, pady=(0, 4))
            load_button.configure(
                state="disabled" if context["page_in_progress"] else "normal",
                text=(
                    "Loading results..."
                    if context["page_in_progress"]
                    else "Load more results"
                ),
            )
        elif load_button.winfo_manager():
            load_button.pack_forget()

    @staticmethod
    def _format_search_results(query, errors):
        reply = (
            f"I couldn't find any matches for “{query}”. They may be hiding; "
            "I'll leave the investigation to you."
        )
        if errors:
            reply += ACCESS_ERRORS_MARKER + "\n".join(errors)
        return reply

    def _open_file_path(self, path):
        try:
            os.startfile(str(path))
        except OSError as error:
            return (
                f"I couldn't open “{path}”: {error}. It has declined to "
                "cooperate.",
                "confused",
            )
        return (f"I'm opening {path}. Try not to lose it.", "happy")

    def _open_file_link(self, path):
        reply, mood = self._open_file_path(path)
        self._add_message(reply, is_user=False)
        self._set_bubble(reply)
        self._react(mood)

    def _respond_to_files(self, text):
        open_match = re.match(r"^\s*open\s+(.+?)\s*$", text, re.IGNORECASE)
        if open_match is None:
            return None

        requested_path = open_match.group(1).strip().strip('"')
        path = Path(requested_path).expanduser()
        if not path.is_absolute():
            candidates = (APP_DIR / path, Path.home() / path)
            path = next((candidate for candidate in candidates if candidate.is_file()), path)
        if not path.is_file():
            return (
                f"I couldn't find “{requested_path}”. Try searching for it and "
                "opening a result. The filesystem is being unhelpful.",
                "confused",
            )
        return self._open_file_path(path)

    def _respond_to_application_command(self, text):
        command = self._normalize_text(text)
        command = re.sub(
            r"^(?:(?:please|edgar|can you|could you)\s+)+", "", command
        )
        match = re.match(r"^(?:open|launch|start)\s+(.+)$", command)
        if match is None:
            return None

        application = match.group(1).strip()
        executable = APPLICATION_COMMANDS.get(application)
        if executable is None:
            return None
        if executable.startswith("https://"):
            try:
                opened = webbrowser.open(executable, new=2)
            except (OSError, webbrowser.Error) as error:
                return (
                    f"I couldn't open your default browser: {error}. It seems "
                    "reluctant.",
                    "confused",
                )
            if not opened:
                return (
                    "I couldn't open a browser window. Check your default browser "
                    "settings and try again; it may need a nudge.",
                    "confused",
                )
            return ("I've opened your default browser. Do try to stay on task.", "happy")
        if os.name != "nt":
            return (
                "Those application shortcuts only work on Windows. I can't "
                "launch that one here, however much we'd like to.",
                "confused",
            )
        try:
            os.startfile(executable)
        except OSError as error:
            return (f"I couldn't open {application}: {error}", "confused")
        return (f"I've opened {application}. Try not to get distracted.", "happy")

    # Window and document command responses
    def _respond_to_window_command(
        self, text
    ) -> Optional[tuple[str, str]]:
        command = self._normalize_text(text)
        command = re.sub(
            r"^(?:(?:please|edgar|can you|could you)\s+)+", "", command
        )
        if command in {
            "open document",
            "open a document",
            "open new document",
            "open a new document",
            "create new document",
            "create a new document",
            "new document",
        }:
            return self._open_document()
        if command in {
            "save",
            "save document",
            "save the document",
            "save open document",
            "save the open document",
            "save current document",
            "save the current document",
        }:
            return self._save_current_document()
        if command in {
            "close file",
            "close the file",
            "close this file",
            "close current file",
            "close the current file",
            "close document",
            "close the document",
            "close this document",
            "close current document",
            "close the current document",
        }:
            return self._close_current_document()
        if command in {
            "close window",
            "close the window",
            "close current window",
            "close the current window",
        }:
            return self._close_current_window()
        if command in {
            "close application",
            "close the application",
            "close current application",
            "close the current application",
            "quit application",
            "quit the application",
        }:
            return self._close_current_application()
        return None

    # Assistant command responses: help, files, time, and date
    def _respond(self, text) -> tuple[str, str]:
        normalized = self._normalize_text(text)
        if normalized in HELP_COMMANDS:
            return (HELP_RESPONSE, "wave")

        window_response = self._respond_to_window_command(text)
        if window_response is not None:
            return window_response

        file_response = self._respond_to_files(text)
        if file_response is not None:
            return file_response

        if TIME_PATTERN.search(normalized):
            return (
                f"It's {datetime.now().strftime('%I:%M %p').lstrip('0')}. "
                "Try to spend it wisely; I have no such plans.",
                "curious",
            )

        if DATE_PATTERN.search(normalized):
            return (
                f"Today is {datetime.now().strftime('%A, %B %d, %Y')}. "
                "Another chance to pretend we're organized.",
                "curious",
            )

        timer_match = TIMER_PATTERN.search(normalized)
        if timer_match:
            return self._respond_to_timer(timer_match)

        checklist_response = self._respond_to_checklist(text, normalized)
        if checklist_response is not None:
            return checklist_response

        notes_response = self._respond_to_notes(text, normalized)
        if notes_response is not None:
            return notes_response

        animation_response = self._respond_to_animation(normalized)
        if animation_response is not None:
            return animation_response

        local_response = self._respond_from_library(normalized)
        if local_response is not None:
            return local_response

        return (
            "I don't know that one. Shocking, I know. Try “help” to see what "
            "I can do, or ask me another way.",
            "think",
        )

    @staticmethod
    def _normalize_text(text):
        normalized = re.sub(r"[^\w\s]", "", text.lower())
        return " ".join(normalized.split())

    def _respond_to_timer(self, timer_match):
        amount = int(timer_match.group(1))
        unit = timer_match.group(2)
        seconds = amount * (60 if unit.startswith("minute") else 1)
        if seconds < 1:
            return (
                "Pick a timer longer than zero seconds. Even I can't work with "
                "nothing.",
                "confused",
            )
        if seconds > 86400:
            return (
                "Timers top out at 24 hours. Even I have limits, inconvenient "
                "though that is.",
                "confused",
            )

        timer_id = None

        def finish_timer():
            self.timer_jobs.discard(timer_id)
            message = (
                f"Your {amount} {unit} timer is up. "
                "Consider this your scheduled interruption."
            )
            self._set_bubble(message)
            self._add_message(message, is_user=False)
            self._react("excited")

        timer_id = self.root.after(seconds * 1000, finish_timer)
        self.timer_jobs.add(timer_id)
        return (
            f"All right, your timer is set for {amount} {unit}. I'll keep an "
            "eye on it.",
            "excited",
        )

    # Notes responses
    def _respond_to_notes(self, text, normalized):
        if normalized in LIST_NOTES_COMMANDS:
            try:
                notes = self._read_notes()
            except (OSError, json.JSONDecodeError, ValueError) as error:
                return (f"I couldn't read your notes: {error}", "confused")
            if not notes:
                return (
                    "You don't have any saved notes yet. Either you're organized "
                    "or very good at hiding them.",
                    "curious",
                )
            return (
                "Here are your notes. I promise to keep my opinions to myself:\n"
                + "\n".join(f"- {note}" for note in notes),
                "curious",
            )

        note_match = NOTE_PATTERN.match(text.strip())
        if note_match is not None:
            note = note_match.group(1).strip()
            try:
                notes = self._read_notes()
                notes.append(note)
                self._save_notes(notes)
            except (OSError, json.JSONDecodeError, ValueError) as error:
                return (f"I couldn't save that note: {error}", "confused")
            return (
                "All right, I've saved that note. Someone has to remember.",
                "happy",
            )

        remove_match = NOTE_REMOVE_PATTERN.match(text.strip())
        if remove_match is None:
            return None
        note_to_remove = next(
            value for value in remove_match.groupdict().values()
            if value is not None
        ).strip().strip('"\'')
        try:
            notes = self._read_notes()
            note_index = next(
                (
                    index
                    for index, note in enumerate(notes)
                    if note.casefold() == note_to_remove.casefold()
                ),
                None,
            )
            if note_index is None:
                return (
                    f"I couldn't find “{note_to_remove}” in your notes. "
                    "It may be hiding elsewhere.",
                    "confused",
                )
            removed_note = notes.pop(note_index)
            self._save_notes(notes)
        except (OSError, json.JSONDecodeError, ValueError) as error:
            return (f"I couldn't update your notes: {error}", "confused")
        return (
            f"I removed this from your notes: {removed_note}. One less thing "
            "for both of us.",
            "happy",
        )

    # Checklist responses
    def _respond_to_checklist(self, text, normalized):
        if normalized in LIST_CHECKLIST_COMMANDS:
            try:
                items = self._read_checklist()
            except (OSError, json.JSONDecodeError, ValueError) as error:
                return (f"I couldn't read your checklist: {error}", "confused")
            if not items:
                return (
                    "Your checklist is empty. A rare and suspicious moment of peace.",
                    "curious",
                )
            return (
                "Here's your checklist. I won't keep score. Much:\n"
                + "\n".join(f"- [ ] {item}" for item in items),
                "curious",
            )

        add_match = CHECKLIST_ADD_PATTERN.match(text.strip())
        if add_match is not None:
            item = next(
                value for value in add_match.groupdict().values()
                if value is not None
            ).strip().strip('"\'')
            try:
                items = self._read_checklist()
                items.append(item)
                self._save_checklist(items)
            except (OSError, json.JSONDecodeError, ValueError) as error:
                return (f"I couldn't update your checklist: {error}", "confused")
            return (
                f"I added “{item}” to your checklist. One thing at a time, I suppose.",
                "happy",
            )

        done_match = CHECKLIST_DONE_PATTERN.match(text.strip())
        if done_match is not None:
            completed_item = done_match.group(1).strip()
            try:
                items = self._read_checklist()
                item_index = next(
                    (
                        index
                        for index, item in enumerate(items)
                        if item.casefold() == completed_item.casefold()
                    ),
                    None,
                )
                if item_index is None:
                    return (
                        f"I couldn't find “{completed_item}” on your checklist. "
                        "It may have escaped.",
                        "confused",
                    )
                item = items.pop(item_index)
                self._save_checklist(items)
            except (OSError, json.JSONDecodeError, ValueError) as error:
                return (f"I couldn't update your checklist: {error}", "confused")
            return (
                f"Checked off “{item}”. Progress, whether we like it or not.",
                "happy",
            )

        remove_match = CHECKLIST_REMOVE_PATTERN.match(text.strip())
        if remove_match is not None:
            item_to_remove = next(
                value for value in remove_match.groupdict().values()
                if value is not None
            ).strip().strip('"\'')
            try:
                items = self._read_checklist()
                item_index = next(
                    (
                        index
                        for index, item in enumerate(items)
                        if item.casefold() == item_to_remove.casefold()
                    ),
                    None,
                )
                if item_index is None:
                    return (
                        f"I couldn't find “{item_to_remove}” on your checklist. "
                        "It may have escaped.",
                        "confused",
                    )
                item = items.pop(item_index)
                self._save_checklist(items)
            except (OSError, json.JSONDecodeError, ValueError) as error:
                return (f"I couldn't update your checklist: {error}", "confused")
            return (
                f"I removed “{item}” from your checklist. It won't be missed.",
                "happy",
            )

        return None

    # Animation and offline small-talk responses
    def _respond_to_animation(self, normalized):
        command_text = self._normalize_text(normalized)
        for phrase, animation in sorted(
            ANIMATION_COMMANDS.items(), key=lambda item: len(item[0]), reverse=True
        ):
            if any(
                command_text == prefix + phrase
                for prefix in ANIMATION_COMMAND_PREFIXES
            ):
                if animation in {"walk", "run", "fly"}:
                    return (
                        f"All right, I'll {animation} to a random spot. "
                        "A little unpredictability never hurt.",
                        animation,
                    )
                return (
                    f"All right, here's my {animation.replace('_', ' ')} "
                    "animation. Try to contain your excitement.",
                    animation,
                )
        return None

    @staticmethod
    def _respond_from_library(normalized):
        for category in LOCAL_RESPONSES.values():
            if any(
                re.search(rf"\b{re.escape(trigger)}\b", normalized)
                for trigger in category.triggers
            ):
                return random.choice(category.replies), category.mood
        return None

    # Application shutdown
    def close(self):
        self.search_in_progress = False
        self.search_generation += 1
        self.active_search = None
        for attribute in (
            "idle_text_job",
            "search_progress_job",
            "search_page_job",
            "search_index_job",
        ):
            job = getattr(self, attribute)
            if job is not None:
                self.root.after_cancel(job)
                setattr(self, attribute, None)
        self._cancel_behavior()
        self._stop_travel()
        if self.animation_job is not None:
            self.root.after_cancel(self.animation_job)
        for timer_job in self.timer_jobs:
            self.root.after_cancel(timer_job)
        self.timer_jobs.clear()
        self.file_index.close()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def _windowless_python_executable():
    interpreter = Path(sys.executable)
    if interpreter.name.casefold() == "python.exe":
        windowless_interpreter = interpreter.with_name("pythonw.exe")
        if windowless_interpreter.is_file():
            return windowless_interpreter
    return interpreter


def _request_administrator_access():
    if os.name != "nt":
        return True

    try:
        is_administrator = ctypes.windll.shell32.IsUserAnAdmin()
        interpreter = _windowless_python_executable()
        if is_administrator:
            if os.path.normcase(str(interpreter)) != os.path.normcase(
                sys.executable
            ):
                subprocess.Popen(
                    [str(interpreter), *sys.argv],
                    cwd=str(Path.cwd()),
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return False
            return True

        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            str(interpreter),
            subprocess.list2cmdline(sys.argv),
            str(Path.cwd()),
            1,
        )
    except (AttributeError, OSError, ctypes.ArgumentError) as error:
        message = f"Edgar couldn't request administrator access:\n{error}"
    else:
        if result > 32:
            return False
        message = (
            "Edgar couldn't restart with administrator access "
            f"(Windows error {result})."
        )

    ctypes.windll.user32.MessageBoxW(None, message, "Edgar", 0x10)
    return False


def _detach_from_console():
    if os.name == "nt":
        ctypes.windll.kernel32.FreeConsole()


if __name__ == "__main__":
    if _request_administrator_access():
        _detach_from_console()
        EdgarCompanion().run()