#!/usr/bin/env python3
"""
====================================================================
  RNK GC USERBOT - WEB EDITION - ONE FILE (igrapiweb transport)

  SAME bot as rnk_gc_userbot_LIVE.py - same engine, same commands,
  same fleet system, same logic. The ONLY difference is the
  transport: instead of the mobile private API (instagrapi), this
  edition talks to Instagram's WEB stack (www.instagram.com) via
  the igrapiweb library - the stack the real website uses.
  Needs:  pip install igrapiweb
  NOTE: the sessionids for THIS edition must be WEB sessionids
  (from a browser logged in at instagram.com) - same SESSION
  SECTION below, RP pastes them there as usual.
====================================================================
Bot: @virfasmihorfadim1  |  Owner: R N K (@praveerfucks)

This single file contains EVERYTHING: the command engine AND the
live Instagram runner. There is no separate engine file, no demo
file, nothing else to keep next to it.

JUST RUN IT (no arguments):

    python3 rnk_gc_userbot_WEB.py

It asks you, in the terminal:
  1. GC thread link (paste the instagram.com/direct/t/<id>/ link)
  2. @virfasmihorfadim1 sessionid - either from the SESSION SECTION at the top of
     this file (RP pastes it there once; then zero prompts) or from a
     hidden prompt (kept only in this process's
     memory, NEVER saved to a file, NEVER paste it in any chat)
  3. It verifies the login + thread, shows the GC members it sees,
     then asks "Start the bot LIVE? [y/N]" - press y and it's live.
     Ctrl+C stops it.

Files this bot creates next to itself (automatic):
  admins.json   - the bot-admin list (!addadmin)
  welcome.json  - your custom welcome (!setwelcome)

Commands are owner/bot-admin ONLY (everyone else is ignored):
  !menu  !ping  !welcome [text]  !setwelcome <text>  !time
  !react <emoji> @user  !unreact @user  !reactoff
  !say <text>  !dsay <text> (max 1000x/bot)  !stop
  !sliderply <text> / !sliderply off - slide-reply every GC message
  !add @user  !kick @user  !giveadmin @user  !removeadmin @user
  !gcnc <name>  !showpfp @user
  !addbot <sessionid>  !bots  !removebot <number>   (multi-bot, below)

MULTI-BOT: Bot 1 is the MAIN bot (@virfasmihorfadim1). The owner can add more bot
accounts live from the GC with
  !addbot <sessionid>
They join as Bot 2, Bot 3, Bot 4... with FULL authority, same as Bot 1
(RP's rule, 2026-11-14): every bot runs commands, executes GC actions
and reacts to the shared !react targets. Two coordination rules keep
the fleet sane: (1) a fleet-wide claim means each message's sends /
actions are executed by exactly ONE bot (reactions are per-bot, so a
target's message collects a reaction from EVERY bot), and (2) only
Bot 1 displays the !menu. !bots lists the fleet, !removebot <n> stops
a bot.
At startup (interactive mode) the file also offers hidden-prompt bot
adding - the safer way, since a sessionid typed in the GC is visible
to every GC member and a sessionid is a full login key.
MULTI-GC (2026-11-28): the fleet serves MANY GCs at once. Add a bot
to a new GC and type !active there (owner/admin) - Bot 1's inbox
watcher spots it within ~5s, activates the GC fleet-wide and
confirms "✅ Bot activated in this GC". !deactive silences one GC,
!gcs lists the active set, and the set persists in active_gcs.json
across restarts (the SESSION SECTION / --thread GC is the seed).
Chat state is isolated per GC - slider, dsay, slide locks and react
targets in GC A never touch GC B - while admins, sudoers and the
custom welcome stay global. A bot that is not a member of an active
GC skips it cleanly.
  !addadmin @user  !removebotadmin @user  !admins
  !coin !shout

Advanced (optional): --thread <id|link>, --session-file <path>,
  --poll <seconds, min 2, default 3>, --check (verify only),
  --self-test (offline sanity tests with a fake client)
====================================================================
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import getpass
import os
import re
import threading
import time
from types import SimpleNamespace
import urllib.request

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

OWNER_NAME = "PRVR"
OWNER_USERNAME = "praveerfucks"          # owner account (always an admin)
BOT_USERNAME = "virfasmihorfadim1"            # the bot / userbot account
TZ = ZoneInfo("Asia/Kolkata")

DSAY_MAX_SENDS = 1000              # !dsay ceiling per bot - RP's explicit
                                   # choice 2026-11-14 after the spam-filter
                                   # risk was laid out ('loop till I stop it');
                                   # !stop ends a run long before this in practice
DSAY_INTERVAL_MS = 600             # !dsay gap per bot, milliseconds (RP)

# ==========================================================================
# SESSION SECTION - RP fills this in ONCE, on his own Mac, and never has
# to type a sessionid at startup again.
#
# HOW: open this file, paste each sessionid between the quotes below,
# save, run. First entry = Bot 1 (must be @virfasmihorfadim1). Add one line per
# extra bot (Bot 2, 3, 4...) - those accounts must already be members
# of the GC. GC_THREAD is optional: paste the GC thread id/link too
# and the bot starts with ZERO prompts.
#
# WARNING: a sessionid is a FULL LOGIN KEY. With this section filled,
# anyone who gets hold of this file owns these accounts. Do not send
# or share the filled file anywhere. Leave the entries empty to fall
# back to the hidden startup prompts instead.
# ==========================================================================
SESSION_IDS = [
     "80756821875%3ArBRoJCImF9fDbk%3A2%3AAYnNvBsveLZLADWhufESXsU7F8ZSffGPyy6VQRQuIw",  # Bot 1 - @virfasmihorfadim1 sessionid here
    
]
GC_THREAD = "3095568340801633"
PROXY = ""  # a public socks4 proxy RP tried 2026-11-27 was dead (connect timeouts) - cleared  # set by RP 2026-11-27. Was: optional - route this bot's web traffic via a proxy,
                # e.g. "socks5h://127.0.0.1:40000" or
                # "http://user:pass@host:port". Leave "" for your
                # normal connection. A different IP is the strongest
                # lever when Instagram rate-limits (429) your usual one.


KNOWN_COOKIE_NAMES = ("sessionid", "ds_user_id", "csrftoken", "mid",
                      "ig_did", "rur", "datr", "sb", "wd")


def _cookies_from_text(text: str):
    """Pull the known instagram cookie pairs out of a messy paste:
    a raw Cookie header line, a full Request Headers block, a cURL
    command, or a HAR export's name/value pairs. Returns a clean
    "k=v; k=v" header string, or None when no sessionid is found."""
    found = {}
    for name, value in re.findall(
            r'"name"\s*:\s*"([A-Za-z0-9_\-]+)"\s*,\s*"value"\s*:\s*"([^"]*)"',
            text):
        if name in KNOWN_COOKIE_NAMES and value:
            found[name] = value
    for name in KNOWN_COOKIE_NAMES:
        if name in found:
            continue
        m = re.search(r"(?<![A-Za-z0-9_\-])" + name + r"\s*=\s*([^;\s\"']+)",
                      text)
        if m:
            found[name] = m.group(1)
    if not found.get("sessionid"):
        return None
    return "; ".join(f"{n}={found[n]}" for n in KNOWN_COOKIE_NAMES
                     if n in found)


def cookie_file_header():
    """Bot 1's full browser cookie set from web_cookies.har /
    web_cookies.txt next to this script, when present."""
    here = os.path.dirname(os.path.abspath(__file__))
    for fname in ("web_cookies.har", "web_cookies.txt"):
        try:
            text = open(os.path.join(here, fname),
                        encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        header = _cookies_from_text(text)
        if header:
            return header
    return None


def configured_sessions() -> list[str]:
    """Sessionids pasted into the SESSION SECTION above (cleaned).
    A web_cookies file, when present, becomes Bot 1's login (the
    full browser cookie set beats a bare sessionid on this stack)."""
    out = [x.strip() for x in SESSION_IDS if isinstance(x, str) and x.strip()]
    header = cookie_file_header()
    if header:
        if out:
            out[0] = header
        else:
            out.append(header)
        print("[ꪹ-᭢-ƙ 🐉 ::  SESSION] web_cookies file found - Bot 1 logs in "
              "with the full browser cookie set from it.")
    return out


ADMINS_FILE = Path(__file__).resolve().parent / "admins.json"
ACTIVE_GCS_FILE = Path(__file__).resolve().parent / "active_gcs.json"
WELCOME_FILE = Path(__file__).resolve().parent / "welcome.json"
SUDO_FILE = Path(__file__).resolve().parent / "sudo.json"

DEFAULT_WELCOME = (
    "Hey everyone! Welcome to the group 🙌\n"
    f"I'm @{BOT_USERNAME}, the group bot run by {OWNER_NAME} "
    f"(@{OWNER_USERNAME}).\n"
    "Type !menu to see everything I can do. Say hi! 👋")

# ALL commands are owner / bot-admin only. Normal GC members' commands
# are ignored silently (no reply - refusal messages would spam the GC).
# This set is kept for reference/back-compat; the gate below applies to
# every known command, not just these.
ADMIN_COMMANDS = {
    "react", "unreact", "reactoff",
    "addadmin", "addbotadmin", "removebotadmin", "removeadmin",
    "sudo", "unsudo", "removesudo",
    "say", "dsay", "stop", "sliderply", "slideon", "slideoff",
    "add", "kick", "giveadmin", "gcnc", "showpfp",
    "menu", "help", "ping", "welcome", "setwelcome", "time",
    "coin", "shout", "admins",
}
# Of those, these are owner-only even for bot admins:
OWNER_ONLY_COMMANDS = {
    "addadmin", "addbotadmin", "removebotadmin",
    "giveadmin", "removeadmin", "setwelcome",
    "sudo", "unsudo", "removesudo",
}


MENU_TEXT = """╭━━━━━━━━━━━━━━━━━━━━━━━━━━╮
       𖤍  ꪹ-᭢-ƙ // 𝗨𝗦𝗘𝗥𝗕𝗢𝗧
╰━━━━━━━━━━━━━━━━━━━━━━━━━━╯

[ SYSTEM INFORMATION ]

  ENGINE    :: ꪹ-᭢-ƙ GC
  INSTANCE  :: @virfasmihorfadim1
  OPERATOR  :: ꪹ-᭢-ƙ
  STATUS    :: OPERATIONAL
  ACCESS    :: RESTRICTED

━━━━━━━━━━━━━━━━━━━━━━━━━━━━

[ 01 ]  REACTION ENGINE

  !react <emoji> @user
  └─ Monitor user messages & react

  !unreact @user
  └─ Terminate reaction monitoring

  !reactoff [@user]
  └─ Disable reaction processes

[ 02 ]  MESSAGE ENGINE

  !say <text>
  └─ Execute single message

  !dsay <text>
  └─ Execute repeated messages [MAX: 1000]
     Every bot sends, sliding on new msgs

  !stop
  └─ Terminate active execution

  !sliderply <text>
  └─ Slide-reply <text> on EVERY message
     from every bot, instantly
     !sliderply off - stop it

  !slideon @user <msg>
  └─ Slide <msg> on EVERY message from
     that one user only
     !slideoff @user - stop it

[ 03 ]  GROUP CONTROL

  !add @user
  └─ Add member to current group

  !kick @user
  └─ Remove member from current group

  !giveadmin @user
  └─ Assign group administrator [OWNER]

  !removeadmin @user
  └─ Revoke group administrator [OWNER]

[ 04 ]  ACCESS CONTROL

  !addadmin @user
  └─ Authorize bot administrator [OWNER]

  !removebotadmin @user
  └─ Revoke bot administrator [OWNER]

  !sudo @user
  └─ Grant sudo access [OWNER]
     (use bot commands, not an admin)

  !unsudo @user
  └─ Revoke sudo access [OWNER]

  !admins
  └─ Retrieve administrator registry

[ 05 ]  UTILITY MODULES

  !coin
  └─ Binary random output

  !shout <text>
  └─ Convert string to uppercase

[ 06 ]  SYSTEM COMMANDS

  !menu / !help
  └─ Display command directory

  !ping
  └─ Every bot reports its speed (ms)

  !welcome
  └─ Display group welcome message

  !time
  └─ Retrieve local timestamp [IST]

[ 07 ]  CUSTOMIZATION

  !welcome <text>
  └─ Send welcome with your own text

  !setwelcome <text>
  └─ Set default welcome message [OWNER]

  !gcnc <name>
  └─ Change group name

  !showpfp @user
  └─ Fetch user profile photo & send here

[ 08 ]  MULTI-BOT SYSTEM

  !addbot <sessionid>
  └─ Add bot instance [OWNER] - Bot 2, 3, 4...
     Full authority; Bot 1 shows the menu

  !bots
  └─ List active bot instances

  !removebot <number>
  └─ Terminate bot instance [OWNER]

  !ingc <GC link>
  └─ Activate that GC for ALL bots [OWNER]

[ 09 ]  MULTI-GC

  !active
  └─ Activate the bot in this GC

  !deactive
  └─ Deactivate the bot in this GC

  !gcs
  └─ List all active GCs

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ꪹ-᭢-ƙ // PRIVATE INSTANCE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━"""


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def clean_username(name: str) -> str:
    """Normalise a username: strip whitespace/@ and lower-case it."""
    return name.strip().lstrip("@").lower()


def send(text: str) -> dict:
    return {"type": "send", "text": text}


# --------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------

class GCState:
    """Per-GC chat state (Multi-GC, RP 2026-11-28): everything that
    must NEVER leak across group chats - !react / !slideon targets,
    the !dsay run, the !sliderply text and its relay chain. Admins,
    sudoers and the custom welcome stay GLOBAL on the engine."""

    def __init__(self, thread_id: int = 0):
        self.thread_id = int(thread_id)
        # username -> emoji : every message from that user gets this reaction
        self.react_targets: dict[str, str] = {}
        # !slideon locks: username -> text slid on EVERY message
        self.slide_targets: dict[str, str] = {}
        # task_id -> repeat-task dict for THIS GC's !dsay runs
        self.active_tasks: dict[int, dict] = {}
        self.dsay_run_id = 0
        self.dsay_text: str | None = None
        # !sliderply text + relay chain for THIS GC
        self.slider_text: str | None = None
        self.chain_item_id: str | None = None
        self.chain_context: str | None = None
        self.chain_head_ts = 0.0
        self.chain_ids: set[str] = set()
        self.chain_noted: set[str] = set()
        self.chain_lock = threading.Lock()


class UserbotEngine:
    """The command engine. Feed it messages, get back action dicts."""

    def __init__(self, admins_path: Path | None = None, rng: random.Random | None = None,
                 welcome_path: Path | None = None, sudo_path: Path | None = None):
        self.admins_path = Path(admins_path) if admins_path else ADMINS_FILE
        self.welcome_path = Path(welcome_path) if welcome_path else WELCOME_FILE
        self.sudo_path = Path(sudo_path) if sudo_path else SUDO_FILE
        self.rng = rng or random.Random()
        self.admins: set[str] = self._load_admins()
        # Sudo users (RP, 2026-11-18): people the OWNER grants bot
        # access with !sudo @user. They can use the bot's commands like
        # admins, but owner-only commands stay owner-only, and they are
        # not bot admins (separate list, sudo.json).
        self.sudoers: set[str] = self._load_sudo()
        self.custom_welcome: str | None = self._load_welcome()
        self._next_task_id = 1
        # !dsay run ids come from one engine-wide sequence so a run id
        # is unique across GCs (runner loops key on it).
        self._dsay_seq = 0
        # Multi-GC: chat state lives in per-GC GCState objects, keyed
        # by thread_id. The DEFAULT state (key = _default_tid) backs
        # the legacy attribute surface below (engine.slider_text etc.)
        # and any message that arrives without a thread_id.
        self._gc_states: dict[int, GCState] = {}
        self._default_tid = 0
        self._chain_lock = threading.Lock()  # legacy alias guard

    # -- per-GC state -----------------------------------------------------

    def gc_state(self, thread_id=None) -> GCState:
        """The GCState for a thread (created on first use). No
        thread_id -> the default GC (the fleet's seed GC once a
        runner has bound it, else key 0)."""
        key = self._default_tid if thread_id is None else int(thread_id)
        state = self._gc_states.get(key)
        if state is None:
            state = self._gc_states[key] = GCState(key)
        return state

    def bind_default_thread(self, thread_id: int) -> None:
        """Runners call this with their seed thread so thread-less
        engine calls (and the legacy attributes) act on that GC."""
        self._default_tid = int(thread_id)

    # Legacy single-GC attribute surface -> the default GC's state.
    @property
    def react_targets(self): return self.gc_state().react_targets

    @property
    def slide_targets(self): return self.gc_state().slide_targets

    @property
    def active_tasks(self): return self.gc_state().active_tasks

    @property
    def dsay_run_id(self): return self.gc_state().dsay_run_id

    @dsay_run_id.setter
    def dsay_run_id(self, v): self.gc_state().dsay_run_id = v

    @property
    def dsay_text(self): return self.gc_state().dsay_text

    @dsay_text.setter
    def dsay_text(self, v): self.gc_state().dsay_text = v

    @property
    def slider_text(self): return self.gc_state().slider_text

    @slider_text.setter
    def slider_text(self, v): self.gc_state().slider_text = v

    @property
    def chain_item_id(self): return self.gc_state().chain_item_id

    @chain_item_id.setter
    def chain_item_id(self, v): self.gc_state().chain_item_id = v

    @property
    def chain_context(self): return self.gc_state().chain_context

    @chain_context.setter
    def chain_context(self, v): self.gc_state().chain_context = v

    @property
    def chain_head_ts(self): return self.gc_state().chain_head_ts

    @chain_head_ts.setter
    def chain_head_ts(self, v): self.gc_state().chain_head_ts = v

    @property
    def chain_ids(self): return self.gc_state().chain_ids

    @property
    def chain_noted(self): return self.gc_state().chain_noted

    # -- custom welcome persistence ----------------------------------------

    def _load_welcome(self) -> str | None:
        try:
            data = json.loads(self.welcome_path.read_text(encoding="utf-8"))
            text = str(data.get("welcome", "")).strip()
            return text or None
        except Exception:
            return None

    def _save_welcome(self) -> None:
        try:
            self.welcome_path.write_text(
                json.dumps({"welcome": self.custom_welcome or ""}, indent=2),
                encoding="utf-8")
        except Exception:
            pass  # persistence is best-effort, same as admins

    def welcome_text(self) -> str:
        return self.custom_welcome or DEFAULT_WELCOME

    # -- admin list persistence -------------------------------------------

    def _load_admins(self) -> set[str]:
        admins = {OWNER_USERNAME}
        try:
            data = json.loads(self.admins_path.read_text(encoding="utf-8"))
            for name in data.get("admins", []):
                admins.add(clean_username(name))
        except (FileNotFoundError, json.JSONDecodeError, AttributeError):
            pass  # no file yet / bad file -> just the owner
        return admins

    def _save_admins(self) -> None:
        payload = {"owner": OWNER_USERNAME, "admins": sorted(self.admins)}
        self.admins_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # -- sudo list persistence ------------------------------------------------

    def _load_sudo(self) -> set[str]:
        sudoers: set[str] = set()
        try:
            data = json.loads(self.sudo_path.read_text(encoding="utf-8"))
            for name in data.get("sudo", []):
                sudoers.add(clean_username(name))
        except (FileNotFoundError, json.JSONDecodeError, AttributeError):
            pass  # no file yet / bad file -> nobody
        return sudoers

    def _save_sudo(self) -> None:
        payload = {"owner": OWNER_USERNAME, "sudo": sorted(self.sudoers)}
        self.sudo_path.write_text(json.dumps(payload, indent=2),
                                  encoding="utf-8")

    def is_owner(self, sender: str) -> bool:
        return clean_username(sender) == OWNER_USERNAME

    def is_admin(self, sender: str) -> bool:
        return clean_username(sender) in self.admins

    def is_sudo(self, sender: str) -> bool:
        return clean_username(sender) in self.sudoers

    def can_use(self, sender: str) -> bool:
        """Who may use bot commands at all: owner, bot admins, sudo users."""
        return self.is_admin(sender) or self.is_sudo(sender)

    # -- main entry point ---------------------------------------------------

    def process_message(self, message: dict) -> list[dict]:
        """Process one incoming message {"sender","text"} -> list of actions.
        An optional "thread_id" selects the GC whose isolated state
        (react/slide targets, dsay, slider) the message acts on."""
        sender = clean_username(str(message.get("sender", "")))
        text = str(message.get("text", "")).strip()
        gc = self.gc_state(message.get("thread_id"))
        actions: list[dict] = []

        # Reaction toggle: EVERY later message from a targeted user gets a
        # reaction action (including, for simplicity, their commands).
        if sender in gc.react_targets:
            actions.append({
                "type": "reaction",
                "emoji": gc.react_targets[sender],
                "target_sender": sender,
            })

        # Slide lock: EVERY message from a !slideon target gets the
        # locked text slid (reply-quoted) onto it.
        if sender in gc.slide_targets:
            actions.append({
                "type": "slide_lock",
                "text": gc.slide_targets[sender],
                "target_sender": sender,
            })

        if not text.startswith("!"):
            return actions  # ordinary chat message: reaction (if any) only

        parts = text[1:].split(maxsplit=1)
        command = parts[0].lower() if parts and parts[0] else ""
        args = parts[1].strip() if len(parts) > 1 else ""

        handler = getattr(self, f"cmd_{command}", None) if command.isalnum() else None
        if handler is None:
            actions.append(send(f"Unknown command: !{command} — try !menu"))
            return actions

        # Permission gate: EVERY command is owner / bot-admin only.
        # Non-admin commands are ignored silently (returning only any
        # reaction already queued) - replying to every member's command
        # would spam the GC, and this bot is the admin's tool, not a
        # public toy.
        if not self.can_use(sender):
            return actions
        if command in OWNER_ONLY_COMMANDS and not self.is_owner(sender):
            return actions  # owner-only: also silent for plain admins

        actions.extend(handler(sender, args, gc))
        return actions

    # Convenience alias matching the {"sender","text"} wording of the spec.
    def handle(self, sender: str, text: str) -> list[dict]:
        return self.process_message({"sender": sender, "text": text})

    # -- General commands ---------------------------------------------------

    def cmd_menu(self, sender: str, args: str, gc=None) -> list[dict]:
        return [send(MENU_TEXT)]

    cmd_help = cmd_menu

    def cmd_ping(self, sender: str, args: str, gc=None) -> list[dict]:
        # !ping -> every bot answers with its OWN speed line
        # ("bot 1 - 13244ms"): the runner turns this into a per-bot
        # report from its last thread-fetch round trip.
        return [{"type": "ping_report"}]

    def cmd_welcome(self, sender: str, args: str, gc=None) -> list[dict]:
        # !welcome <text>  -> the bot sends YOUR text as the welcome, verbatim
        #                     (e.g. "!welcome agya sher" sends "agya sher")
        # !welcome         -> the saved custom welcome, or the built-in one
        text = (args or "").strip()
        if text:
            return [send(text)]
        return [send(self.welcome_text())]

    def cmd_setwelcome(self, sender: str, args: str, gc=None) -> list[dict]:
        text = (args or "").strip()
        if not text:
            return [send("Current welcome msg:\n" + self.welcome_text()
                         + "\n\nSet your own: !setwelcome <your text>")]
        if text.lower() == "reset":
            self.custom_welcome = None
            self._save_welcome()
            return [send("✅ Welcome msg reset to the default one.")]
        self.custom_welcome = text
        self._save_welcome()
        return [send(f"✅ Your welcome msg is set. !welcome will now send:\n{text}")]

    def cmd_time(self, sender: str, args: str, gc=None) -> list[dict]:
        now = datetime.now(TZ).strftime("%d %b %Y, %I:%M %p %Z")
        return [send(f"🕒 {now}")]

    # -- Admin commands -----------------------------------------------------

    def cmd_react(self, sender: str, args: str, gc=None) -> list[dict]:
        # Expected: !react <emoji> @username
        tokens = args.split()
        if len(tokens) < 2:
            return [send("Usage: !react <emoji> @username  e.g. !react 😂 @someone")]
        emoji, target = tokens[0], clean_username(tokens[-1])
        if not target:
            return [send("Usage: !react <emoji> @username")]
        gc = gc or self.gc_state()
        gc.react_targets[target] = emoji
        return [send(f"Reaction ON: I'll react {emoji} to every message from @{target} ✅")]

    def cmd_unreact(self, sender: str, args: str, gc=None) -> list[dict]:
        gc = gc or self.gc_state()
        target = clean_username(args.split()[-1]) if args.split() else ""
        if target and target in gc.react_targets:
            del gc.react_targets[target]
            return [send(f"Reaction OFF for @{target} ✅")]
        return [send(f"I wasn't reacting to @{target}." if target
                     else "Usage: !unreact @username")]

    def cmd_reactoff(self, sender: str, args: str, gc=None) -> list[dict]:
        tokens = args.split()
        if tokens:  # !reactoff @user behaves like !unreact @user
            return self.cmd_unreact(sender, args, gc)
        (gc or self.gc_state()).react_targets.clear()
        return [send("All reactions OFF ✅")]

    def cmd_slideon(self, sender: str, args: str, gc=None) -> list[dict]:
        # !slideon @username <msg> - slide <msg> on EVERY message that
        # user sends, until !slideoff. Username first, then the text.
        tokens = args.split(maxsplit=1)
        if len(tokens) < 2:
            return [send("Usage: !slideon @username <message>  "
                         "e.g. !slideon @someone sher")]
        target = clean_username(tokens[0])
        msg = tokens[1].strip()
        if not target or not msg:
            return [send("Usage: !slideon @username <message>")]
        (gc or self.gc_state()).slide_targets[target] = msg
        return [send(f"🔒 Slide lock ON: every message from @{target} "
                     f"gets a slide: {msg}")]

    def cmd_slideoff(self, sender: str, args: str, gc=None) -> list[dict]:
        # !slideoff @username - stop one lock; bare !slideoff stops all.
        target = clean_username(args.split()[-1]) if args.split() else ""
        gc = gc or self.gc_state()
        if not target:
            gc.slide_targets.clear()
            return [send("All slide locks OFF ✅")]
        if target in gc.slide_targets:
            del gc.slide_targets[target]
            return [send(f"Slide lock OFF for @{target} ✅")]
        return [send(f"No slide lock on @{target}.")]

    def cmd_addadmin(self, sender: str, args: str, gc=None) -> list[dict]:
        # NOTE: grants BOT admin only (this bot's admin list, admins.json).
        # It does NOT promote anyone to Instagram GC admin - that is a
        # manual Instagram UI action and is not automated here.
        target = clean_username(args.split()[-1]) if args.split() else ""
        if not target:
            return [send("Usage: !addadmin @username")]
        self.admins.add(target)
        self._save_admins()
        return [send(f"✅ @{target} is now a BOT admin. "
                     f"(Bot admin only - not an Instagram GC admin.)")]

    def cmd_removebotadmin(self, sender: str, args: str, gc=None) -> list[dict]:
        target = clean_username(args.split()[-1]) if args.split() else ""
        if not target:
            return [send("Usage: !removebotadmin @username")]
        if target == OWNER_USERNAME:
            return [send(f"@{OWNER_USERNAME} is the owner and can't be removed 👑")]
        if target in self.admins:
            self.admins.discard(target)
            self._save_admins()
            return [send(f"✅ @{target} removed from bot admins.")]
        return [send(f"@{target} isn't a bot admin.")]

    cmd_addbotadmin = cmd_addadmin

    # -- GC management (executed by the live transport; the engine only
    #    decides + emits the action). The bot itself must be a GC admin
    #    for kick / giveadmin / removeadmin to actually work on
    #    Instagram - if it isn't, the transport reports the failure.

    def _gc_target(self, args: str, usage: str):
        target = clean_username(args.split()[-1]) if args.split() else ""
        return target

    def cmd_add(self, sender: str, args: str, gc=None) -> list[dict]:
        target = self._gc_target(args, "!add")
        if not target:
            return [send("Usage: !add @username")]
        return [{"type": "thread_add_user", "username": target}]

    def cmd_kick(self, sender: str, args: str, gc=None) -> list[dict]:
        target = self._gc_target(args, "!kick")
        if not target:
            return [send("Usage: !kick @username")]
        if target in (OWNER_USERNAME, BOT_USERNAME):
            return [send(f"Can't kick @{target} - owner/bot are protected 👑")]
        return [{"type": "thread_remove_user", "username": target}]

    def cmd_giveadmin(self, sender: str, args: str, gc=None) -> list[dict]:
        target = self._gc_target(args, "!giveadmin")
        if not target:
            return [send("Usage: !giveadmin @username")]
        return [{"type": "thread_promote_admin", "username": target}]

    def cmd_removeadmin(self, sender: str, args: str, gc=None) -> list[dict]:
        # GC admin demotion (pair of !giveadmin). BOT-admin removal moved
        # to !removebotadmin - see the menu.
        target = self._gc_target(args, "!removeadmin")
        if not target:
            return [send("Usage: !removeadmin @username")]
        if target == OWNER_USERNAME:
            return [send(f"@{OWNER_USERNAME} is the owner - can't demote 👑")]
        return [{"type": "thread_demote_admin", "username": target}]

    def cmd_gcnc(self, sender: str, args: str, gc=None) -> list[dict]:
        # !gcnc <new name> - rename the group chat.
        title = (args or "").strip()
        if not title:
            return [send("Usage: !gcnc <new group name>")]
        return [{"type": "thread_update_title", "title": title}]

    def cmd_showpfp(self, sender: str, args: str, gc=None) -> list[dict]:
        # !showpfp @user - fetch that user's profile photo live and send
        # it into the GC (executed by the runner).
        target = clean_username(args.split()[-1]) if args.split() else ""
        if not target:
            return [send("Usage: !showpfp @username")]
        return [{"type": "send_user_pfp", "username": target}]

    def cmd_admins(self, sender: str, args: str, gc=None) -> list[dict]:
        listing = ", ".join(f"@{a}" for a in sorted(self.admins))
        text = f"👑 Bot admins (owner: {OWNER_NAME}): {listing}"
        if self.sudoers:
            sudo = ", ".join(f"@{a}" for a in sorted(self.sudoers))
            text += f"\n🛡️ Sudo users: {sudo}"
        return [send(text)]

    # -- slider relay state helpers ------------------------------------

    def note_chain_item(self, thread_id, item_id: str, context, ts_ms: float) -> None:
        """A poll saw a fresh slideable (non-command) message: move
        THAT GC's chain head to it - once per id, and never backwards
        to something much older than the current head."""
        if not item_id:
            return
        gc = self.gc_state(thread_id)
        with gc.chain_lock:
            if item_id in gc.chain_ids or item_id in gc.chain_noted:
                return
            if ts_ms and gc.chain_head_ts and ts_ms < gc.chain_head_ts - 5000:
                return
            gc.chain_noted.add(item_id)
            if len(gc.chain_noted) > 2000:
                for key in list(gc.chain_noted)[:1000]:
                    gc.chain_noted.discard(key)
            gc.chain_item_id = item_id
            gc.chain_context = context or None
            if ts_ms:
                gc.chain_head_ts = ts_ms

    def seed_chain_item(self, thread_id, item_id: str, context, ts_ms: float) -> None:
        """Self-start: set THAT GC's head only when its relay has none."""
        gc = self.gc_state(thread_id)
        with gc.chain_lock:
            if gc.chain_item_id or not item_id:
                return
            gc.chain_item_id = item_id
            gc.chain_context = context or None
            if ts_ms:
                gc.chain_head_ts = ts_ms

    def chain_advance(self, thread_id, new_id, new_context) -> None:
        """A hop landed in a GC: the new slide becomes THAT GC's
        shared head - every bot's next hop there targets it."""
        gc = self.gc_state(thread_id)
        with gc.chain_lock:
            if new_id:
                gc.chain_ids.add(str(new_id))
                if len(gc.chain_ids) > 2000:
                    for key in list(gc.chain_ids)[:1000]:
                        gc.chain_ids.discard(key)
                gc.chain_item_id = str(new_id)
                gc.chain_context = new_context or None
                gc.chain_head_ts = time.time() * 1000

    def cmd_sudo(self, sender: str, args: str, gc=None) -> list[dict]:
        # !sudo @user (owner-only): grant bot access without making the
        # person a bot admin. They can use commands; owner-only
        # commands (including !sudo itself) stay owner-only.
        target = self._gc_target(args, "!sudo")
        if not target:
            return [send("Usage: !sudo @username")]
        if target == OWNER_USERNAME:
            return [send(f"@{OWNER_USERNAME} is the owner - already has "
                         "full access 👑")]
        if target in self.admins:
            return [send(f"@{target} is already a bot admin - full "
                         "access already ✅")]
        self.sudoers.add(target)
        self._save_sudo()
        return [send(f"🛡️ @{target} now has SUDO access: they can use "
                     "the bot's commands (owner-only commands stay "
                     "owner-only).")]

    def cmd_unsudo(self, sender: str, args: str, gc=None) -> list[dict]:
        target = self._gc_target(args, "!unsudo")
        if not target:
            return [send("Usage: !unsudo @username")]
        if target == OWNER_USERNAME:
            return [send(f"@{OWNER_USERNAME} is the owner and can't "
                         "lose access 👑")]
        if target in self.sudoers:
            self.sudoers.discard(target)
            self._save_sudo()
            return [send(f"✅ @{target}'s sudo access removed.")]
        return [send(f"@{target} doesn't have sudo access.")]

    def cmd_removesudo(self, sender: str, args: str, gc=None) -> list[dict]:
        return self.cmd_unsudo(sender, args, gc)

    def cmd_say(self, sender: str, args: str, gc=None) -> list[dict]:
        if not args:
            return [send("Usage: !say <text>")]
        return [send(args)]  # exactly once - never a loop

    def _dsay_task(self, gc) -> dict:
        return {
            "type": "repeat_task",
            "run_id": gc.dsay_run_id,
            "text": gc.dsay_text,
            "thread_id": gc.thread_id,
            "max_sends": DSAY_MAX_SENDS,
            "interval_seconds": DSAY_INTERVAL_MS / 1000,
            "stoppable_with": "!stop",
            "planned_sends": [gc.dsay_text] * DSAY_MAX_SENDS,
        }

    def cmd_dsay(self, sender: str, args: str, gc=None) -> list[dict]:
        # Bounded repeat. EVERY bot in the fleet runs its own loop for
        # the run (each send slides on the newest GC message); !stop
        # ends all loops. A fleet-mate processing the SAME !dsay message
        # joins the active run instead of starting a competing one.
        gc = gc or self.gc_state()
        if not args:
            return [send("Usage: !dsay <text>")]
        if gc.dsay_run_id and gc.dsay_text == args:
            return [self._dsay_task(gc)]  # join the running loop, no re-announce
        self._dsay_seq += 1
        gc.dsay_run_id = self._dsay_seq
        gc.dsay_text = args
        task = self._dsay_task(gc)
        gc.active_tasks[gc.dsay_run_id] = task
        return [task, send(f"🔁 \"{args}\" — every bot repeating, sliding "
                           f"on new messages, {DSAY_INTERVAL_MS}ms apart, "
                           f"up to {DSAY_MAX_SENDS}x per bot. !stop ends it.")]

    def cmd_stop(self, sender: str, args: str, gc=None) -> list[dict]:
        # Ends THIS GC's !dsay run (loops watch that GC's dsay_run_id);
        # other GCs keep running. Reaction toggles are separate.
        gc = gc or self.gc_state()
        was_running = bool(gc.dsay_run_id) or bool(gc.active_tasks)
        gc.dsay_run_id = 0
        gc.dsay_text = None
        gc.active_tasks.clear()
        if was_running:
            return [send("🛑 Stopped the !dsay repeat (all bots).")]
        return [send("Nothing running to stop.")]

    def cmd_sliderply(self, sender: str, args: str, gc=None) -> list[dict]:
        # !sliderply <text> - reply-bot mode: while ON, EVERY message in
        # the GC (any member, text or media) instantly gets a slide-reply
        # carrying <text> from every bot. !sliderply off stops it.
        # State lives in the shared engine, so all bots start/stop together.
        gc = gc or self.gc_state()
        arg = (args or "").strip()
        if not arg:
            state = f'ON ("{gc.slider_text}")' if gc.slider_text else "OFF"
            return [send(f"🎯 !sliderply is {state}. Usage: !sliderply <text> "
                         "to start, !sliderply off to stop.")]
        if arg.lower() == "off":
            if gc.slider_text:
                gc.slider_text = None
                return [send("🛑 !sliderply OFF - no more slide replies.")]
            return [send("!sliderply is already off.")]
        gc.slider_text = arg
        return [send(f"🎯 !sliderply ON: every message in this GC gets a "
                     f"slide-reply \"{arg}\" from every bot, instantly - "
                     "bots slide each other too, and keep the chain going "
                     "on their own when the GC is quiet. "
                     "!sliderply off to stop.")]

    # -- Fun commands ---------------------------------------------------------

    def cmd_coin(self, sender: str, args: str, gc=None) -> list[dict]:
        return [send(f"🪙 @{sender} flipped: {self.rng.choice(['Heads', 'Tails'])}")]

    def cmd_shout(self, sender: str, args: str, gc=None) -> list[dict]:
        if not args:
            return [send("Usage: !shout <text>")]
        return [send(args.upper() + " 📢")]




# ==========================================================================
# LIVE RUNNER (igrapiweb - Instagram WEB stack, sessionid login)
# ==========================================================================


BOT_USERNAME = "virfasmihorfadim1"
# SPEED: reaction/slide latency ~= the poll interval (there is no DM
# push for this client). Default poll is 1s and reactions/slides fire
# the moment a poll sees the message; fleet polls are staggered 0.35s
# apart, so with several bots live something checks every few hundred
# ms. The floor is 0.5s. Tighter polling invites Instagram
# rate-limits/restrictions on the bot accounts - RP asked for bullet
# speed anyway; 1s default is the balance point.
MIN_POLL_SECONDS = 0.5
DEFAULT_POLL_SECONDS = 1
SEND_DELAY_SECONDS = 0.3  # between outgoing SENDS only (reactions: no delay)
# !sliderply RELAY, maxed threading (RP 2026-11-19): NO turn-taking,
# NO pacing - every bot runs its own loop at full speed on the shared
# chain head. A hop is one send; the moment it finishes, the bot hops
# again. Fleet output = bots x (1 / send time). The only pause is a
# short backoff after a FAILED send, so a refusal doesn't spin-hammer.
SLIDER_IDLE_SECONDS = 0.06       # loop sleep while OFF / headless
SLIDER_ERROR_BACKOFF_SECONDS = 0.4  # pause after a failed hop only
WATCHER_SECONDS = 5.0              # Bot 1 inbox scan for !active in new GCs
# Halt on repeated failure (2026-11-19): a broken send loop must stop and
# report once, not retry every poll - the JS edition hammered the same
# directThread error dozens of times live (2026-11-18) with no halt.
RELAY_MAX_CONSECUTIVE_FAILURES = 5


def extract_thread_id(raw: str) -> int:
    """Accept a raw thread id or a full instagram.com/direct/t/<id>/ link."""
    raw = (raw or "").strip()
    match = re.search(r"/direct/t/(\d+)", raw)
    if match:
        return int(match.group(1))
    if raw.isdigit():
        return int(raw)
    raise ValueError(
        f"Could not find a thread id in {raw!r}. "
        "Pass the number after /direct/t/ in the GC link.")


def read_sessionid(session_file: str | None) -> str:
    """Sessionid ONLY from env var or a local private file. Never from argv
    (argv shows in process lists / shell history) and never hardcoded."""
    if session_file:
        sid = Path(session_file).read_text(encoding="utf-8").strip()
    else:
        sid = os.environ.get("IG_SESSIONID", "").strip()
    if not sid:
        raise ValueError(
            "No sessionid found. Set it in YOUR terminal only:\n"
            "    export IG_SESSIONID='...'\n"
            "or pass --session-file <private file>. Never paste it in a chat "
            "and never write it into a .py file.")
    return sid


# ---------------------------------------------------------------------------
# Online runner (client is injected, so tests can pass a fake)
# ---------------------------------------------------------------------------

class OnlineRunner:
    def __init__(self, engine, client, thread_id: int,
                 poll_seconds: int = DEFAULT_POLL_SECONDS,
                 role: str = "main", fleet=None, bot_label: str = "",
                 start_delay: float = 0.0):
        self.engine = engine
        self.client = client
        self.thread_id = int(thread_id)
        self.poll_seconds = max(MIN_POLL_SECONDS, float(poll_seconds))
        # Multi-GC: per-thread polling contexts (seen ids, baseline,
        # usernames, membership-skip). The primary thread's context
        # backs the legacy attributes below.
        self._ctxs: dict[int, dict] = {}
        self._ctx(self.thread_id)
        self.last_poll_fresh = 0
        bind = getattr(engine, "bind_default_thread", None)
        if bind is not None:
            bind(self.thread_id)
        # Multi-bot fleet v2: EVERY bot holds full authority. "main" is
        # Bot 1 - it alone also displays the !menu and runs the fleet
        # commands (!addbot/!bots/!removebot). Sends/actions for a given
        # message are claimed fleet-wide so exactly one bot executes them;
        # reactions are never claimed (every bot reacts).
        self.role = role
        self.fleet = fleet
        self.bot_label = bot_label
        self.start_delay = start_delay  # staggers the fleet's polls
        self.stop_event = threading.Event()
        self._relay_fail_streak = 0  # consecutive failed relay hops
        self._relay_last_error: str | None = None
        self._last_fetch_ms: int | None = None
        self._poll_fail_streak = 0

    def stop(self) -> None:
        self.stop_event.set()

    # -- per-GC polling contexts ------------------------------------------

    def _ctx(self, thread_id: int) -> dict:
        ctx = self._ctxs.get(int(thread_id))
        if ctx is None:
            ctx = self._ctxs[int(thread_id)] = {
                "seen": set(), "baseline": False, "usernames": {},
                "disabled": False, "fails": 0, "title": "",
            }
        return ctx

    @property
    def seen_ids(self): return self._ctx(self.thread_id)["seen"]

    @seen_ids.setter
    def seen_ids(self, v): self._ctx(self.thread_id)["seen"] = v

    @property
    def baseline_done(self): return self._ctx(self.thread_id)["baseline"]

    @baseline_done.setter
    def baseline_done(self, v): self._ctx(self.thread_id)["baseline"] = bool(v)

    @property
    def username_by_pk(self): return self._ctx(self.thread_id)["usernames"]

    @username_by_pk.setter
    def username_by_pk(self, v): self._ctx(self.thread_id)["usernames"] = v

    def active_thread_ids(self) -> list[int]:
        """The GCs this bot polls: the fleet's active set, or just the
        seed thread when running without a fleet."""
        if self.fleet is not None:
            return self.fleet.active_thread_ids()
        return [self.thread_id]

    # -- slider relay ----------------------------------------------------

    def _relay_loop(self) -> None:
        """The slider relay driver thread: an independent max-speed
        loop per bot. While the slider is ON and a chain head exists,
        this bot hops continuously - the next send starts the moment
        the previous one returns. No turns, no pacing (RP 2026-11-19).
        """
        while not self.stop_event.is_set():
            hopped = False
            for tid in self.active_thread_ids():
                gc = self.engine.gc_state(tid)
                if not gc.slider_text or not gc.chain_item_id:
                    continue
                try:
                    ok = self._relay_hop(tid)
                except Exception as exc:
                    self._relay_last_error = (str(exc).split("\n")[0][:160]
                                              or "send failed")
                    print(f"[ꪹ-᭢-ƙ 🐉] relay hop failed (GC {tid}): {exc}")
                    ok = False
                self._relay_after_hop(ok, tid)
                hopped = hopped or ok
                if not ok:
                    self.stop_event.wait(SLIDER_ERROR_BACKOFF_SECONDS)
            if not hopped:
                self.stop_event.wait(SLIDER_IDLE_SECONDS)

    def _relay_after_hop(self, ok: bool, thread_id: int | None = None) -> None:
        """Count consecutive failed hops. After
        RELAY_MAX_CONSECUTIVE_FAILURES failures in a row, turn the slider
        OFF fleet-wide (shared engine state) and report ONCE on this
        terminal - RP alone, never into the GC. A broken send loop
        retrying every poll is not speed; RP restarts it with
        !sliderply <text> once the cause is fixed. A successful hop
        resets the streak, so a passing blip never halts the slider."""
        tid = int(thread_id or self.thread_id)
        streaks = getattr(self, "_relay_streaks", None)
        if streaks is None:
            streaks = self._relay_streaks = {}
        if ok:
            streaks[tid] = 0
            self._relay_last_error = None
            return
        streaks[tid] = streaks.get(tid, 0) + 1
        if streaks[tid] < RELAY_MAX_CONSECUTIVE_FAILURES:
            return
        err = self._relay_last_error or "send failed"
        streaks[tid] = 0
        gc = self.engine.gc_state(tid)
        gc.slider_text = None
        with gc.chain_lock:
            gc.chain_item_id = None
        print(f"[ꪹ-᭢-ƙ 🐉] 🛑 slider HALTED in GC {tid} on "
              f"{self.bot_label or 'this bot'}: "
              f"{err} ({RELAY_MAX_CONSECUTIVE_FAILURES}x in a row) - relay "
              f"stopped for that GC, no more sends. Restart with "
              f"!sliderply <text> in that GC.")

    def _relay_tick(self, thread_id: int | None = None) -> bool:
        """One relay iteration for one GC (the loop runs it
        continuously; tests call it directly). Returns True when a
        hop landed."""
        tid = int(thread_id or self.thread_id)
        gc = self.engine.gc_state(tid)
        if not gc.slider_text or not gc.chain_item_id:
            return False
        ok = self._relay_hop(tid)
        self._relay_after_hop(ok, tid)
        return ok

    def _send_slide(self, reply_stub, thread_id: int):
        """One slide send; returns the created message object (its .id
        is the next chain head) or raises."""
        return self.client.direct_send(
            self.engine.gc_state(thread_id).slider_text,
            thread_ids=[int(thread_id)],
            reply_to_message=reply_stub)

    def _relay_hop(self, thread_id: int | None = None) -> bool:
        tid = int(thread_id or self.thread_id)
        engine = self.engine
        gc = engine.gc_state(tid)
        head_id = gc.chain_item_id
        head_context = gc.chain_context
        if not head_id or not gc.slider_text:
            return False
        # Fast path: slide on the head id directly; when the send's
        # response carries the new message's id, the chain hops
        # id -> id with NO thread fetch in between.
        try:
            stub = SimpleNamespace(
                id=head_id, client_context=head_context or "")
            sent = self._send_slide(stub, tid)
            new_id = getattr(sent, "id", None)
            if new_id:
                engine.chain_advance(
                    tid, new_id, getattr(sent, "client_context", None))
                return True
        except Exception as exc:
            self._relay_last_error = (str(exc).split("\n")[0][:160]
                                      or "send failed")
        # Resync: the send usually DID land - only its id was
        # unreadable. ONE light fetch (5 messages): if my newest own
        # message is newer than the head, advance to it WITHOUT
        # sending again. (The old code slid the same head a second
        # time and fetched 20 - about 3s per hop.)
        try:
            thread = self.client.direct_thread(tid, amount=5)
            messages = list(getattr(thread, "messages", []) or [])
            mine = next(
                (m for m in messages
                 if getattr(m, "is_sent_by_viewer", False)), None)
            if mine is not None and str(getattr(mine, "id", "")) != str(head_id):
                engine.chain_advance(
                    tid, getattr(mine, "id", None),
                    getattr(mine, "client_context", None))
                return True
            head_msg = next(
                (m for m in messages
                 if str(getattr(m, "id", "")) == str(head_id)), None)
            if head_msg is None:
                self._relay_last_error = "chain head gone (message unsent?)"
                with gc.chain_lock:
                    gc.chain_item_id = None
                return False
            # The head is real but my send never landed: slide it once.
            sent = self._send_slide(head_msg, tid)
            new_id = getattr(sent, "id", None)
            if new_id:
                engine.chain_advance(
                    tid, new_id, getattr(sent, "client_context", None))
                return True
            thread = self.client.direct_thread(tid, amount=5)
            messages = list(getattr(thread, "messages", []) or [])
            mine = next(
                (m for m in messages
                 if getattr(m, "is_sent_by_viewer", False)), None)
            if mine is not None and str(getattr(mine, "id", "")) != str(head_id):
                engine.chain_advance(
                    tid, getattr(mine, "id", None),
                    getattr(mine, "client_context", None))
                return True
            self._relay_last_error = "slide sent but its id never appeared"
        except Exception as exc:
            self._relay_last_error = (str(exc).split("\n")[0][:160]
                                      or "send failed")
            print(f"[ꪹ-᭢-ƙ 🐉] relay resync failed: {exc}")
        return False

    # -- reading ------------------------------------------------------------

    def refresh_usernames(self, thread, thread_id: int | None = None) -> None:
        usernames = self._ctx(int(thread_id or self.thread_id))["usernames"]
        for user in getattr(thread, "users", []) or []:
            pk = getattr(user, "pk", None)
            username = getattr(user, "username", None)
            if pk is not None and username:
                usernames[int(pk)] = username

    def poll_once(self, thread_id: int | None = None) -> list[tuple[str, str]]:
        """Fetch ONE GC's thread once (default: the seed GC). First
        poll of a GC = baseline (no actions for old messages). STOP
        commands (!stop, !sliderply off) are handled BEFORE anything
        else in the poll: during a slide flood the off command used
        to sit behind ~20 queued chain messages, each costing a full
        network send, so stopping took minutes. Now it lands within
        one poll. State is per-GC: seen ids, baseline, usernames and
        the engine's GCState for this thread only."""
        tid = int(thread_id or self.thread_id)
        ctx = self._ctx(tid)
        if ctx["disabled"]:
            return []
        gc = self.engine.gc_state(tid)
        _fetch_t0 = time.monotonic()
        thread = self.client.direct_thread(tid, amount=50)
        self._last_fetch_ms = int((time.monotonic() - _fetch_t0) * 1000)
        ctx["fails"] = 0
        self.refresh_usernames(thread, tid)
        title = getattr(thread, "title", "") or ""
        if title:
            ctx["title"] = title
            if self.fleet is not None:
                self.fleet.note_title(tid, title)
        messages = list(getattr(thread, "messages", []) or [])
        was_baseline = ctx["baseline"]
        # Phase 0: collect this poll's new messages, oldest -> newest.
        fresh: list[tuple] = []
        for msg in reversed(messages):
            msg_id = str(getattr(msg, "id", ""))
            if not msg_id or msg_id in ctx["seen"]:
                continue
            ctx["seen"].add(msg_id)
            if not ctx["baseline"]:
                continue  # history: remember it, don't react to it
            if getattr(msg, "is_sent_by_viewer", False):
                continue  # the bot's own message
            sender = ctx["usernames"].get(int(getattr(msg, "user_id", 0)))
            if not sender:
                continue  # unknown sender (left the group etc.) - skip safely
            fresh.append((msg, msg_id, sender))
        # Phase 1: STOP commands jump the queue.
        remaining: list[tuple] = []
        for msg, msg_id, sender in fresh:
            text = getattr(msg, "text", "") or ""
            low = text.strip().lower()
            is_stop = low == "!stop" or (
                low.startswith("!sliderply")
                and low.split()[1:2] == ["off"])
            if is_stop and self.engine.can_use(sender):
                self._handle_message(msg, msg_id, sender, text, tid)
            elif sender in gc.slide_targets:
                # Slide-locked users jump the queue too: the lock
                # slide used to wait ~3s behind every other fresh
                # message's sends (~1s each). Media messages count
                # as well - the engine answers a text-less message
                # with just the slide/reaction actions.
                self._handle_message(msg, msg_id, sender, text, tid)
            else:
                remaining.append((msg, msg_id, sender))
        # Phase 2: everything else in order. Polls no longer slide - they NOTE each fresh slideable
        # message (media included) as the relay's chain head; the
        # relay loop does the actual sliding, one paced hop at a time.
        acted: list[tuple[str, str]] = []
        for msg, msg_id, sender in remaining:
            text = getattr(msg, "text", None)
            if gc.slider_text and not (text or "").startswith("!"):
                ts = getattr(msg, "timestamp", None)
                ts_ms = ts.timestamp() * 1000 if hasattr(ts, "timestamp") else 0
                self.engine.note_chain_item(
                    tid, msg_id, getattr(msg, "client_context", None), ts_ms)
            if not text:
                continue  # media / sticker / reaction-only item
            acted.append((sender, text))
            self._handle_message(msg, msg_id, sender, text, tid)
        # Relay self-start: slider ON but the chain has no head (quiet
        # GC, fresh start) -> seed it from the newest slideable message
        # so the relay starts without waiting for a human message.
        if was_baseline and gc.slider_text and not gc.chain_item_id:
            for m in messages:  # newest first
                if not getattr(m, "is_sent_by_viewer", False) \
                        and not (getattr(m, "text", "") or "").startswith("!"):
                    ts = getattr(m, "timestamp", None)
                    ts_ms = ts.timestamp() * 1000 if hasattr(ts, "timestamp") else 0
                    self.engine.seed_chain_item(
                        tid, str(getattr(m, "id", "")),
                        getattr(m, "client_context", None), ts_ms)
                    break
        self.last_poll_fresh = len(fresh)
        ctx["baseline"] = True
        return acted

    def _handle_message(self, msg, msg_id: str, sender: str, text: str,
                        thread_id: int | None = None) -> None:
        """GC/fleet commands (Bot 1) or the engine + execute, for one
        already-collected message in one GC."""
        tid = int(thread_id or self.thread_id)
        if self._gc_command(sender, text, tid):
            return  # !active / !deactive / !gcs handled (or consumed)
        if self.role == "main" and self._fleet_command(sender, text, tid):
            if self.fleet is not None:
                self.fleet.claim(f"{tid}:{msg_id}")  # consumed fleet-wide
            return  # !addbot / !bots / !removebot / !ingc handled by the fleet
        command = text.strip().lstrip("!").split(maxsplit=1)[0].lower() \
            if text.strip().startswith("!") else ""
        actions = self.engine.process_message(
            {"sender": sender, "text": text, "thread_id": tid})
        self.execute(actions, reply_to_msg_id=msg_id,
                     msg_id=msg_id, command=command, thread_id=tid)

    # -- GC management commands (Bot 1 acts; every bot consumes) ----------

    def _gc_command(self, sender: str, text: str, thread_id: int) -> bool:
        """!active / !deactive / !gcs (Multi-GC). Returns True when the
        message was one of them (consumed). Owner/bot-admin only, and
        only Bot 1 acts - the other bots consume silently so exactly
        one reply is posted. (!active in a GC the fleet is NOT polling
        yet is caught by Bot 1's inbox watcher instead.)"""
        if self.fleet is None:
            return False
        stripped = text.strip()
        cmd = stripped.lower().split(maxsplit=1)[0] if stripped else ""
        if cmd not in ("!active", "!deactive", "!gcs"):
            return False
        if not (self.engine.is_owner(sender) or self.engine.is_admin(sender)):
            return True  # consumed silently, like other admin commands
        if self.role != "main":
            return True  # Bot 1 handles GC management
        tid = int(thread_id)
        try:
            if cmd == "!active":
                if tid in self.fleet.active_thread_ids():
                    self.client.direct_send(
                        "✅ Bot is already active in this GC",
                        thread_ids=[tid])
                else:
                    self.fleet.activate_thread(
                        tid, self._ctx(tid).get("title", ""))
                    self.client.direct_send(
                        "✅ Bot activated in this GC", thread_ids=[tid])
            elif cmd == "!deactive":
                self.client.direct_send(
                    "🛑 Bot deactivated in this GC - going silent here. "
                    "Type !active (or add me again) to bring the fleet back.",
                    thread_ids=[tid])
                self.fleet.deactivate_thread(tid)
            else:  # !gcs
                self.client.direct_send(self.fleet.describe_gcs(),
                                        thread_ids=[tid])
        except Exception as exc:  # a hiccup must not kill the poll loop
            print(f"[ꪹ-᭢-ƙ 🐉] GC command failed: {exc}")
        return True

    # -- fleet commands (handled by Bot 1 in the runner, not the engine) ----

    def _fleet_command(self, sender: str, text: str,
                       thread_id: int | None = None) -> bool:
        """!addbot / !bots / !removebot / !ingc. Returns True if the
        message was a fleet command (consumed). Owner-only: anyone
        else's fleet command is consumed silently, like every other
        non-admin command. Replies go to the GC the command was typed
        in (thread_id)."""
        if self.fleet is None:
            return False
        tid = int(thread_id or self.thread_id)
        stripped = text.strip()
        cmd = stripped.lower().split(maxsplit=1)[0] if stripped else ""
        if cmd not in ("!addbot", "!bots", "!removebot", "!ingc"):
            return False
        if not self.engine.is_owner(sender):
            return True
        try:
            if cmd == "!bots":
                self.client.direct_send(self.fleet.describe(),
                                        thread_ids=[tid])
            elif cmd == "!removebot":
                parts = stripped.split()
                try:
                    number = int(parts[1])
                except (IndexError, ValueError):
                    number = 0
                self.client.direct_send(self.fleet.remove_bot(number),
                                        thread_ids=[tid])
            elif cmd == "!ingc":
                # Multi-GC: !ingc ACTIVATES that GC for the whole
                # fleet (the bots join it and keep serving the GCs
                # they already serve).
                parts = stripped.split(maxsplit=1)
                arg = parts[1] if len(parts) > 1 else ""
                runs = re.findall(r"\d{6,}", arg)
                if not runs:
                    self.client.direct_send(
                        "Usage: !ingc <GC link or thread id> - activates "
                        "that GC for ALL bots (owner only).",
                        thread_ids=[tid])
                else:
                    new_id = int(max(runs, key=len))
                    result = self.fleet.activate_gc(new_id, self.client)
                    self.client.direct_send(result, thread_ids=[tid])
                    if new_id in self.fleet.active_thread_ids():
                        self.client.direct_send(
                            "ꪹ-᭢-ƙ 🐉 bots are here ✅",
                            thread_ids=[new_id])
            else:  # !addbot
                parts = stripped.split(maxsplit=1)
                sid = parts[1].strip() if len(parts) > 1 else ""
                if not sid:
                    self.client.direct_send(
                        "Usage: !addbot <sessionid of the new bot account> "
                        "(owner only). That account must already be a member "
                        "of this GC.", thread_ids=[tid])
                else:
                    self.client.direct_send(
                        self.fleet.add_bot_by_session(sid, tid),
                        thread_ids=[tid])
        except Exception as exc:  # a fleet hiccup must not kill the poll loop
            print(f"[ꪹ-᭢-ƙ 🐉] fleet command failed: {exc}")
        return True

    # -- acting -------------------------------------------------------------

    def _bot_no(self) -> str:
        head = (self.bot_label or "").split("(")[0]
        digits = "".join(ch for ch in head if ch.isdigit())
        return digits or "1"

    def execute(self, actions: list[dict], reply_to_msg_id: str | None = None,
                msg_id: str | None = None, command: str = "",
                thread_id: int | None = None) -> None:
        tid = int(thread_id or self.thread_id)
        reactions = [a for a in actions if a.get("type") == "reaction"]
        # !dsay repeats are never claimed either: EVERY bot starts its
        # own loop for the run (RP: not only one bot spamming).
        for task in (a for a in actions if a.get("type") == "repeat_task"):
            self.start_dsay_loop(task)
        others = [a for a in actions
                  if a.get("type") not in ("reaction", "repeat_task",
                                           "ping_report")]
        # Reactions FIRST and from EVERY bot: a !react target's message
        # collects one reaction per live bot. No delay, never claimed.
        for action in reactions:
            if reply_to_msg_id is not None:
                try:
                    self.client.direct_send_reaction(
                        tid, int(reply_to_msg_id),
                        emoji=action.get("emoji", "❤️"))
                except Exception as exc:
                    print(f"[ꪹ-᭢-ƙ 🐉] reaction failed (best effort): {exc}")
        # !ping: EVERY bot answers with its own speed line (never
        # claimed) - the ms is this bot's last thread-fetch round
        # trip, i.e. its real connection speed to Instagram.
        for _ in (a for a in actions if a.get("type") == "ping_report"):
            ms = getattr(self, "_last_fetch_ms", None)
            if ms is None:
                _t0 = time.monotonic()
                try:
                    self.client.direct_thread(tid, amount=1)
                    ms = int((time.monotonic() - _t0) * 1000)
                except Exception:
                    ms = None
            line = (f"bot {self._bot_no()} - {ms}ms" if ms is not None
                    else f"bot {self._bot_no()} - no signal")
            try:
                self.client.direct_send(line, thread_ids=[tid])
            except Exception as exc:
                print(f"[ꪹ-᭢-ƙ 🐉] ping reply failed: {exc}")
        if not others:
            return
        if command in ("menu", "help") and self.role != "main":
            return  # the !menu is displayed by Bot 1 only (owner's rule)
        if self.fleet is not None and msg_id is not None \
                and not self.fleet.claim(f"{tid}:{msg_id}"):
            return  # a fleet-mate already executed this message's actions
        order = {"slide_lock": 1, "thread_add_user": 0, "thread_remove_user": 0,
                 "thread_promote_admin": 0, "thread_demote_admin": 0,
                 "thread_update_title": 0, "thread_set_photo": 0,
                 "send_user_pfp": 0, "send": 2}
        for action in sorted(others, key=lambda a: order.get(a.get("type"), 9)):
            kind = action.get("type")
            if kind == "send":
                self.client.direct_send(action["text"], thread_ids=[tid])
                time.sleep(SEND_DELAY_SECONDS)
            elif kind == "slide_lock":
                # Slide the locked text onto the target's message.
                # execute() carries the message id, not the object -
                # the send only needs .id to build the quote.
                try:
                    self.client.direct_send(
                        action.get("text", ""), thread_ids=[tid],
                        reply_to_message=(
                            SimpleNamespace(id=reply_to_msg_id)
                            if reply_to_msg_id else None))
                except Exception as exc:
                    print(f"[ꪹ-᭢-ƙ 🐉] slide lock send failed: {exc}")
            elif kind in ("thread_add_user", "thread_remove_user",
                          "thread_promote_admin", "thread_demote_admin"):
                self.execute_gc_action(kind, action.get("username", ""), tid)
            elif kind == "thread_update_title":
                self.execute_update_title(action.get("title", ""), tid)
            elif kind == "send_user_pfp":
                self.send_user_pfp(action.get("username", ""), tid)

    def execute_update_title(self, title: str,
                             thread_id: int | None = None) -> None:
        """!gcnc - verified instagrapi method (update_title/)."""
        tid = int(thread_id or self.thread_id)
        try:
            ok = self.client.direct_thread_update_title(tid, title)
            if not ok:
                raise RuntimeError("Instagram returned a non-ok status")
            self.client.direct_send(f"✅ Group name changed to: {title}",
                                    thread_ids=[tid])
        except Exception as exc:
            self.client.direct_send(
                "⚠️ Couldn't change the group name: "
                f"{str(exc).splitlines()[0][:150] if str(exc) else exc}. "
                "Group settings usually require this bot to be a GC admin.",
                thread_ids=[tid])

    def _download_image(self, url: str, filename: str) -> Path:
        """Download an image. FIRST choice: the bot's own authenticated
        instagrapi session (Instagram's CDN often refuses bare downloaders
        - a likely cause of the first live !showpfp failure).
        Fallback: a plain browser-UA fetch."""
        data = b""
        private = getattr(self.client, "private", None)
        if private is not None:
            try:
                resp = private.get(url, timeout=30)
                data = getattr(resp, "content", b"") or b""
            except Exception:
                data = b""
        if not data:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; "
                                           "Intel Mac OS X 10_15_7)",
                              "Referer": "https://www.instagram.com/"})
            data = urllib.request.urlopen(req, timeout=30).read()
        if not data:
            raise RuntimeError("empty download")
        path = Path(__file__).resolve().parent / filename
        path.write_bytes(data)
        return path

    def send_user_pfp(self, username: str,
                      thread_id: int | None = None) -> None:
        tid = int(thread_id or self.thread_id)
        """!showpfp - live profile-photo lookup, downloaded and sent into
        the GC with the verified direct_send_photo. The plain lookup can
        fail on some accounts, so v1/gql variants are tried too; if the
        photo SEND itself fails, the direct link is posted instead so
        the GC still gets the pfp."""
        url = None
        last_exc: Exception | None = None
        for method in ("user_info_by_username", "user_info_by_username_v1",
                       "user_info_by_username_gql"):
            fn = getattr(self.client, method, None)
            if fn is None:
                continue
            try:
                info = fn(username)
            except Exception as exc:
                last_exc = exc
                continue
            url = (getattr(info, "profile_pic_url_hd", None)
                   or getattr(info, "profile_pic_url", None))
            if url:
                break
        if not url:
            detail = (str(last_exc).splitlines()[0][:150]
                      if last_exc is not None and str(last_exc)
                      else "no profile photo on that account / lookup failed")
            self.client.direct_send(
                f"⚠️ Couldn't fetch @{username}'s profile photo: {detail}",
                thread_ids=[tid])
            return
        try:
            path = self._download_image(str(url), f"pfp_{username}.jpg")
            try:
                self.client.direct_send_photo(path, thread_ids=[tid])
            finally:
                try:
                    path.unlink()
                except OSError:
                    pass
            self.client.direct_send(f"📸 @{username}'s profile photo",
                                    thread_ids=[tid])
        except Exception as exc:
            self.client.direct_send(
                f"⚠️ @{username}'s photo send failed "
                f"({str(exc).splitlines()[0][:120] if str(exc) else exc}) - "
                f"direct link: {url}",
                thread_ids=[tid])

    def execute_gc_action(self, kind: str, username: str,
                          thread_id: int | None = None) -> None:
        tid = int(thread_id or self.thread_id)
        """GC membership/admin actions. !add uses a verified instagrapi
        method. Kick / giveadmin / removeadmin have NO instagrapi method,
        so they use the direct_v2 endpoints from Instagram's own Direct
        endpoint family (remove_users/, add_admins/, remove_admins/ -
        the same family as the verified add_user/). If Instagram rejects
        one (e.g. the bot is not a GC admin), the failure is reported in
        the GC instead of crashing or pretending it worked."""
        try:
            uid = int(self.client.user_id_from_username(username))
        except Exception as exc:
            self.client.direct_send(
                f"⚠️ Couldn't find user @{username} ({exc})", thread_ids=[tid])
            return
        label = {"thread_add_user": f"added @{username} to the GC ✅",
                 "thread_remove_user": f"removed @{username} from the GC ✅",
                 "thread_promote_admin": f"@{username} is now a GC admin 👑✅",
                 "thread_demote_admin": f"@{username} is no longer a GC admin ✅"}[kind]
        try:
            if kind == "thread_add_user":
                ok = self.client.direct_thread_add_users(tid, [uid])
            elif kind == "thread_remove_user":
                ok = self._private_thread_action("remove_users", uid, tid)
            elif kind == "thread_promote_admin":
                ok = self._private_thread_action("add_admins", uid, tid)
            else:
                ok = self._private_thread_action("remove_admins", uid, tid)
            if not ok:
                raise RuntimeError("Instagram returned a non-ok status")
            self.client.direct_send(label, thread_ids=[tid])
        except Exception as exc:
            self.client.direct_send(self._friendly_gc_error(kind, username, exc),
                                    thread_ids=[tid])

    @staticmethod
    def _friendly_gc_error(kind: str, username: str, exc: Exception) -> str:
        raw = str(exc)
        if "1545037" in raw or "Not everyone can be added" in raw:
            # Per RP (2026-11-14): what decides this is the TARGET's own
            # privacy setting ("who can add me to group chats"), NOT whether
            # they follow the bot. Users on the default setting can be
            # added by anyone; users who restricted it cannot be added.
            return (f"⚠️ Couldn't add @{username}: THEIR privacy setting "
                    "doesn't allow being added to group chats. Instagram "
                    "lets every user control who can add them to a GC, and "
                    f"@{username} has that restricted - so Instagram refused "
                    "the add. Anyone on the default setting can be added "
                    "normally; this is not a bot problem.")
        if "not_admin" in raw:
            return ("⚠️ @virfasmihorfadim1 is not an admin of this GC - group "
                    "actions (kick / admin changes) need GC admin. "
                    "Make the bot an admin in the group settings, "
                    "then try again.")
        if "404" in raw:
            return (f"⚠️ Instagram's API doesn't offer that action "
                    f"(tried for @{username}, got 404). Do it from the group "
                    "settings in the Instagram app instead.")
        if "403" in raw:
            return (f"⚠️ Instagram refused that for @{username} (403). "
                    "Usual cause: @virfasmihorfadim1 is not an admin of this GC.")
        short = raw.splitlines()[0][:180] if raw else exc.__class__.__name__
        return (f"⚠️ Couldn't do that for @{username}: {short} "
                "(usual cause: @virfasmihorfadim1 is not a GC admin)")

    def _private_thread_action(self, action: str, uid: int,
                               thread_id: int | None = None) -> bool:
        tid = int(thread_id or self.thread_id)
        # All three thread-membership actions live in the SAME direct_v2
        # endpoint family, listed together in Instagram's Direct endpoint
        # catalog next to the verified add_user/:
        #   remove_users/   (kick)        <- plural; singular 404'd live
        #   add_admins/     (giveadmin)   <- replaces the promote_admin guess
        #   remove_admins/  (removeadmin) <- replaces the demote_admin guess
        # All take the add_user payload shape: user_ids as a JSON list.
        # (The bot itself must be a GC admin for these to succeed; if it
        # isn't, Instagram answers 403 and the GC gets that explanation.)
        endpoint = f"direct_v2/threads/{tid}/{action}/"
        data = {"_uuid": getattr(self.client, "uuid", ""),
                "user_ids": json.dumps([str(uid)])}
        result = self.client.private_request(endpoint, data=data, with_signature=False)
        return isinstance(result, dict) and result.get("status", "ok") == "ok"

    def start_dsay_loop(self, task: dict) -> None:
        """Start this bot's !dsay loop for the task's GC in a
        background thread (the poll loop must stay free to react /
        take !stop). One loop per run per GC."""
        run_id = task.get("run_id")
        loops = getattr(self, "_dsay_loops", None)
        if loops is None:
            loops = self._dsay_loops = {}
        alive = loops.get(run_id)
        if alive is not None and alive.is_alive():
            return  # already looping this run
        self._dsay_run_id = run_id  # legacy marker (latest run)
        thread = threading.Thread(
            target=self._dsay_loop, args=(task,), daemon=True,
            name=f"dsay-{run_id}-{self.bot_label or 'bot'}")
        loops[run_id] = thread
        self._dsay_thread = thread
        thread.start()

    def _dsay_loop(self, task: dict) -> None:
        run_id = task.get("run_id")
        tid = int(task.get("thread_id") or self.thread_id)
        gc = self.engine.gc_state(tid)
        text = task.get("text", "")
        max_sends = int(task.get("max_sends", DSAY_MAX_SENDS))
        interval = float(task.get("interval_seconds", DSAY_INTERVAL_MS / 1000))
        sends = 0
        while sends < max_sends:
            if self.stop_event.is_set() or gc.dsay_run_id != run_id:
                break  # !stop in THIS GC, or a newer !dsay there took over
            target = self._latest_message(tid)
            try:
                if target is not None:
                    # Slide (swipe-reply) on the newest message, whoever
                    # sent it - instagrapi sets replied_to_* from this.
                    self.client.direct_send(
                        text, thread_ids=[tid],
                        reply_to_message=target)
                else:
                    self.client.direct_send(text, thread_ids=[tid])
            except Exception:
                try:  # slide failed -> fall back to a plain send
                    self.client.direct_send(text, thread_ids=[tid])
                except Exception as exc:
                    print(f"[ꪹ-᭢-ƙ 🐉] dsay send failed (GC {tid}): {exc}")
                    break
            sends += 1
            if sends < max_sends:
                time.sleep(interval)
        print(f"[ꪹ-᭢-ƙ 🐉] dsay run {run_id} on {self.bot_label or 'this bot'} "
              f"in GC {tid}: {sends} sends done")

    def _latest_message(self, thread_id: int | None = None):
        """Newest message in that GC not sent by THIS bot account: the
        slide target. (Thread messages come newest-first.)"""
        try:
            thread = self.client.direct_thread(
                int(thread_id or self.thread_id), amount=5)
            msgs = getattr(thread, "messages", []) or []
            for m in msgs:
                if not getattr(m, "is_sent_by_viewer", False):
                    return m
            return msgs[0] if msgs else None
        except Exception:
            return None

    # -- inbox watcher (Bot 1: catches !active in brand-new GCs) ----------

    def _watcher_tick(self) -> None:
        """One inbox scan: a GC the fleet is not polling yet whose
        latest message is !active from the owner / a bot admin gets
        activated for the whole fleet, with the confirmation posted
        there. Lightweight: one inbox fetch per tick."""
        if self.fleet is None or self.role != "main":
            return
        inbox = getattr(self.client, "inbox_threads", None)
        if inbox is None:
            return
        try:
            threads = inbox() or []
        except Exception:
            return
        active = set(self.fleet.active_thread_ids())
        for t in threads:
            try:
                tid = int(getattr(t, "thread_id", 0) or 0)
                if not tid or tid in active:
                    continue
                if (getattr(t, "last_text", "") or "").strip().lower() \
                        != "!active":
                    continue
                users = getattr(t, "users", {}) or {}
                sender = users.get(int(getattr(t, "last_sender", 0) or 0), "")
                if not sender or not (self.engine.is_owner(sender)
                                      or self.engine.is_admin(sender)):
                    continue
                self.fleet.activate_thread(tid, getattr(t, "title", "") or "")
                active.add(tid)
                try:
                    self.client.direct_send("✅ Bot activated in this GC",
                                            thread_ids=[tid])
                except Exception:
                    pass
                print(f"[ꪹ-᭢-ƙ 🐉] activated GC {tid} "
                      f"(!active from @{sender})")
            except Exception:
                continue

    def _watcher_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self._watcher_tick()
            except Exception:
                pass  # the watcher must never take the bot down
            self.stop_event.wait(WATCHER_SECONDS)

    # -- main loop ----------------------------------------------------------

    def run_forever(self) -> None:
        if self.start_delay:
            self.stop_event.wait(self.start_delay)
        label = self.bot_label or f"@{BOT_USERNAME}"
        tids = self.active_thread_ids()
        print(f"[ꪹ-᭢-ƙ 🐉] {label} live in {len(tids)} GC(s) {tids} "
              f"(poll every {self.poll_seconds}s). Ctrl+C to stop.")
        # The slider relay runs on its own thread beside the poll loop.
        threading.Thread(target=self._relay_loop, daemon=True,
                         name=f"relay-{label}").start()
        if self.role == "main":
            threading.Thread(target=self._watcher_loop, daemon=True,
                             name=f"watcher-{label}").start()
        while not self.stop_event.is_set():
            round_fresh = 0
            round_ok = True
            for tid in self.active_thread_ids():
                ctx = self._ctx(tid)
                if ctx["disabled"]:
                    continue
                try:
                    self.poll_once(tid)
                    round_fresh += getattr(self, "last_poll_fresh", 0)
                except KeyboardInterrupt:
                    raise
                except Exception as exc:  # keep a long-running bot alive
                    round_ok = False
                    if not ctx["baseline"]:
                        # Never once fetched this GC: this bot is
                        # probably not a member. A few tries, then
                        # skip it cleanly instead of erroring forever.
                        ctx["fails"] = ctx.get("fails", 0) + 1
                        if ctx["fails"] >= 3:
                            ctx["disabled"] = True
                            print(f"[ꪹ-᭢-ƙ 🐉] {label}: GC {tid} can't be "
                                  f"fetched (not a member?) - skipping it")
                            continue
                    self._poll_fail_streak = \
                        getattr(self, "_poll_fail_streak", 0) + 1
                    err = (f"{exc.__class__.__name__}: "
                           f"{str(exc).splitlines()[0][:160] if str(exc) else ''}")
                    if err != getattr(self, "_last_poll_error", ""):
                        self._last_poll_error = err
                        print(f"[ꪹ-᭢-ƙ 🐉] poll failed ({label}, GC {tid}): "
                              f"{err} (same error will not be re-printed)")
            if round_ok:
                _streak = getattr(self, "_poll_fail_streak", 0)
                if _streak >= 5:
                    print(f"[ꪹ-᭢-ƙ 🐉] poll back ({label}) after "
                          f"{_streak} failed tries ✅")
                self._poll_fail_streak = 0
                self._last_poll_error = ""
            # Adaptive speed (maxed out, RP 2026-11-18): while any GC's
            # slider or a slide lock is ON the poll floor is 0.2s, and
            # whenever a poll actually found new activity the next
            # round comes after just 0.05s - back-to-back polling
            # while a GC is hot, calm when quiet.
            wait = self.poll_seconds
            for tid in self.active_thread_ids():
                gc = self.engine.gc_state(tid)
                if gc.slider_text or gc.slide_targets:
                    wait = min(wait, 0.2)
                    break
            if round_fresh:
                wait = min(wait, 0.05)
            self.stop_event.wait(wait)


def build_client(sessionid: str, expected_username: str | None = None):
    """WEB edition: igrapiweb client logged in by a WEB sessionid.
    Same contract as the instagrapi edition: returns (client,
    username); with expected_username set (the MAIN bot), any other
    account's session is refused."""
    client = WebBotClient(sessionid)
    username = client.username
    if expected_username:
        if username and username.lower() != expected_username.lower():
            raise SystemExit(
                f"That session logs in as @{username}, not "
                f"@{expected_username}. The main bot must run on its "
                "own account's session - exiting.")
        if not username:
            # Username not scraped from the page: fall back to the
            # session's user id, which for the main bot is a known
            # constant (@virfasmihorfadim1 = 33572921879, from its verified
            # mobile login). Any other id is refused as Bot 1.
            if int(client.user_id or 0) != 33572921879:
                raise SystemExit(
                    "That session's user id does not match the main "
                    "bot account (@virfasmihorfadim1) and its username could not "
                    "be confirmed - refusing to run it as Bot 1.")
            username = expected_username
            print("[ꪹ-᭢-ƙ 🐉] main-bot identity confirmed by user id "
                  "(username not scraped)")
    print(f"[ꪹ-᭢-ƙ 🐉] logged in as @{username} \u2705 (web)")
    return client, username


import uuid as _uuid

try:
    from igrapiweb.protocol import _UA as _WEB_UA
except Exception:  # library layout changed - a plain browser UA works too
    _WEB_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
               "AppleWebKit/537.36 (KHTML, like Gecko) "
               "Chrome/126.0.0.0 Safari/537.36")


class _WebSessionShim:
    """A requests.Session-shaped facade over the web client's cookie
    dict, for the two places the runner touches client.private
    directly (image downloads)."""

    def __init__(self, sock):
        self._sock = sock
        self.cookies = sock.cookies  # plain dict: .get() works

    def get(self, url, timeout=30):
        import requests
        return requests.get(url, timeout=timeout)

    def post(self, url, data=None, headers=None, timeout=30):
        import requests
        jar = {k: v for k, v in self._sock.cookies.items() if v}
        return requests.post(url, data=data or {}, headers=headers or {},
                             cookies=jar, timeout=timeout)


class WebBotClient:
    """The instagrapi-shaped client surface the runner was built
    against, implemented on igrapiweb (Instagram WEB stack):
    sends/quotes/reactions via the web GraphQL mutations the site
    itself fires, group actions via igrapiweb's group mutations,
    thread fetches via the web direct_v2 API, realtime echoes over
    the DGW socket (used to recover created item ids)."""

    def __init__(self, sessionid: str):
        # macOS python.org builds ship an empty OpenSSL trust store,
        # which kills the realtime websocket with
        # CERTIFICATE_VERIFY_FAILED. Point the default SSL context
        # at certifi's bundle - always present (requests needs it).
        try:
            import certifi
            os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        except Exception:
            pass
        try:
            from igrapiweb import make_ig_web_socket
            from igrapiweb import webapi as webapi_module
        except ImportError as exc:
            raise SystemExit(
                "igrapiweb is not installed - run: pip install igrapiweb"
            ) from exc
        self._webapi = webapi_module
        proxy = (globals().get("PROXY") or "").strip() \
            or os.environ.get("IG_PROXY") or None
        # A pasted entry can be a bare sessionid OR a full browser
        # Cookie header ("sessionid=...; ds_user_id=...; csrftoken=
        # ...; mid=...; ig_did=..."). The full set carries the device
        # cookies www's API layer expects - a bare sessionid can load
        # pages yet get 302s from api/v1. Auto-detect and use it.
        if "sessionid=" in sessionid:
            cookies = {}
            for part in sessionid.split(";"):
                if "=" in part:
                    k, v = part.strip().split("=", 1)
                    if k and v:
                        cookies[k] = v
            if cookies.get("sessionid"):
                print("[ꪹ-᭢-ƙ 🐉 ::  LOGIN] using a full browser cookie set "
                      f"({len(cookies)} cookies)")
                self.sock = make_ig_web_socket(cookies=cookies,
                                               proxy=proxy)
            else:
                self.sock = make_ig_web_socket(sessionid=sessionid,
                                               proxy=proxy)
        else:
            self.sock = make_ig_web_socket(sessionid=sessionid,
                                           proxy=proxy)
        self.uuid = str(_uuid.uuid4())
        raw_id = str(self.sock.user.get("id") or "")
        self.user_id = int(raw_id) if raw_id.isdigit() else 0
        if not self.user_id:
            raise SystemExit(
                "That sessionid yielded no user id - this edition needs "
                "a WEB sessionid (from a browser at instagram.com).")
        self.username = self._verify_identity()
        self._pk_to_username: dict[int, str] = {self.user_id: self.username}
        self._mobile_fetch_noted = False
        self._socket_live = False
        self._mobile_first = False
        # Group-action meta captured from MY OWN thread fetches (the
        # mobile host serves them; the library's meta call hits the
        # walled www host and returns empty - that false-empty meta
        # is what made !kick claim "not admin" and !add misfire).
        # Per-thread meta (Multi-GC fix, 2026-11-28): keyed by the
        # legacy thread_id -> {"v2": msys id, "admins": set, "eimu":
        # {username: eimu}}. Single shared slots mixed GC A's meta
        # into GC B's group actions once several GCs were polled.
        self._thread_meta: dict[int, dict] = {}
        self._known_item_ids: set = set()
        self._known_mids: set = set()
        self._mid_by_item: dict[str, str] = {}
        self._own_item_ids: list[str] = []
        self.sock.ev.on("messages.upsert", self._on_upsert)
        self.private = _WebSessionShim(self.sock)
        # Realtime pipes: own-send echoes (item-id recovery) and the
        # reaction fallback channel. A connect failure degrades
        # those two, nothing else - sends ride the GraphQL HTTP
        # path and id recovery falls back to thread fetches - so
        # warn and continue instead of killing a logged-in bot.
        try:
            self.sock.connect()
            self._socket_live = True
        except Exception as exc:
            print(f"[ꪹ-᭢-ƙ 🐉] realtime socket connect failed ({exc}) "
                  "- continuing without live echoes.")

    def _web_headers(self, referer="https://www.instagram.com/direct/inbox/"):
        """The full header fingerprint www's own frontend sends -
        api/v1 answers from this stack get 429/302 when requests
        arrive with a thin header set, however valid the session."""
        cookies = self.sock.cookies
        return {"User-Agent": _WEB_UA,
                "X-IG-App-ID": "1217981644879628",
                "X-CSRFToken": cookies.get("csrftoken", ""),
                "X-ASBD-ID": "129477",
                "X-IG-WWW-Claim": "0",
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
                "Referer": referer}

    def _plain_get(self, path, params=None):
        """GET on www with the full web header fingerprint; raises
        with the RAW status/body so log lines show Instagram's
        actual answer."""
        import requests
        cookies = self.sock.cookies
        resp = requests.get(
            "https://www.instagram.com" + path,
            params=params or {},
            headers=self._web_headers(),
            cookies={k: v for k, v in cookies.items() if v},
            proxies=({"https": self.sock.proxy, "http": self.sock.proxy}
                     if self.sock.proxy else None),
            timeout=25, allow_redirects=False)
        if resp.status_code != 200:
            raise RuntimeError(
                f"HTTP {resp.status_code}: "
                + " ".join(resp.text[:140].split()))
        return resp.json() or {}

    def _scrape_username(self) -> str:
        """Find this account's username in the logged-in inbox page
        HTML: the username printed nearest the account's own user
        id. Pure page data - no api/v1 involved."""
        import re as _re
        from collections import Counter
        import requests
        cookies = self.sock.cookies
        try:
            resp = requests.get(
                "https://www.instagram.com/direct/inbox/",
                headers={"User-Agent": _WEB_UA},
                cookies={k: v for k, v in cookies.items() if v},
                proxies=({"https": self.sock.proxy,
                          "http": self.sock.proxy}
                         if self.sock.proxy else None),
                timeout=25, allow_redirects=False)
        except Exception:
            return ""
        if resp.status_code != 200:
            return ""
        html = resp.text or ""
        pk = str(self.user_id)
        pat = _re.compile(
            r'\\?"username\\?"\s*:\s*\\?"([A-Za-z0-9._]{1,30})\\?"')
        hits = []
        start = 0
        while True:
            i = html.find(pk, start)
            if i < 0:
                break
            window = html[max(0, i - 700): i + 700]
            hits.extend(pat.findall(window))
            start = i + len(pk)
        if not hits:
            return ""
        return Counter(hits).most_common(1)[0][0]

    def _verify_identity(self) -> str:
        """Prove the web session and learn the username WITHOUT
        depending on the api/v1 identity endpoints: those have
        answered 429/302 for days on end (a pattern flag, not a
        normal cooldown) while www happily serves the same session
        its logged-in pages. Proof = the inbox page's token bundle
        (fb_dtsg is only served to logged-in sessions). api/v1 is
        still tried once as a bonus; its refusal no longer kills a
        session the web layer has already accepted."""
        from igrapiweb.webapi import ensure_csrftoken
        from igrapiweb.graphql import web_graphql_scrape_tokens
        cookies = self.sock.cookies
        try:
            ensure_csrftoken(cookies, proxy=self.sock.proxy)
        except Exception:
            pass

        tokens = {}
        try:
            tokens = web_graphql_scrape_tokens(
                cookies, proxy=self.sock.proxy) or {}
        except Exception as exc:
            print(f"[ꪹ-᭢-ƙ 🐉 ::  LOGIN] page-token scrape failed: {exc}")
        web_proven = bool(tokens.get("fb_dtsg"))
        if web_proven:
            print("[ꪹ-᭢-ƙ 🐉 ::  LOGIN] web session confirmed - www serves this "
                  "session its logged-in inbox page")

        username = self._scrape_username() if web_proven else ""
        if username:
            print(f"[ꪹ-᭢-ƙ 🐉 ::  LOGIN] username from the inbox page: @{username}")
            return username

        # Bonus: one api/v1 attempt with the full fingerprint.
        api_error = ""
        try:
            body = self._plain_get(f"/api/v1/users/{self.user_id}/info/")
            username = ((body.get("user") or {}).get("username")) or ""
        except Exception as exc:
            api_error = str(exc)
        if username:
            return username
        if web_proven:
            print(f"[ꪹ-᭢-ƙ 🐉 ::  LOGIN] api/v1 identity unavailable ({api_error}) "
                  "- continuing on the web-session proof; identity is "
                  "anchored to the session's user id")
            return ""
        detail = f"api/v1 said: {api_error}" if api_error else \
            "the inbox page carried no login tokens"
        raise SystemExit(
            "Couldn't verify that web session - www did not accept "
            f"it as a web login at all ({detail}). The session is "
            "most likely expired, or not a browser session for this "
            "stack.")

    # -- realtime bookkeeping ---------------------------------------------------

    def _on_upsert(self, evt) -> None:
        try:
            for m in (evt or {}).get("messages") or []:
                key = m.get("key") or {}
                raw = m.get("message") or {}
                iid = str(key.get("id") or raw.get("item_id") or "")
                mid = raw.get("message_id")
                if iid and mid:
                    self._mid_by_item[iid] = str(mid)
                    if len(self._mid_by_item) > 2000:
                        for k in list(self._mid_by_item)[:1000]:
                            del self._mid_by_item[k]
                if key.get("fromMe") and iid:
                    self._own_item_ids.append(iid)
                    if len(self._own_item_ids) > 500:
                        del self._own_item_ids[:250]
        except Exception:
            pass  # bookkeeping must never break the socket thread

    # -- identity -----------------------------------------------------------------

    def user_id_from_username(self, username: str) -> int:
        # Resolution order matters (live failure, 2026-11-28): the
        # library's resolve_user_id asks www's api/v1 - the walled
        # host - so !add/!kick died at "Couldn't find user" before
        # any group action ran. Own caches and the mobile host first;
        # www is only the last resort.
        pk = self._resolve_pk_any(username)
        if not pk:
            raise RuntimeError(f"user not found: {username}")
        return int(pk)

    def user_info_by_username(self, username: str):
        info = self.sock.get_user(username) or {}
        url = info.get("profile_pic_url")
        pk = info.get("pk")
        return SimpleNamespace(
            pk=int(pk) if str(pk or "").isdigit() else 0,
            username=info.get("username") or username,
            profile_pic_url_hd=url, profile_pic_url=url)

    # -- thread fetch ----------------------------------------------------------------

    def _media_ns(self, m):
        if not isinstance(m, dict):
            return None
        candidates = ((m.get("image_versions2") or {}).get("candidates")) or []
        cand_ns = [SimpleNamespace(url=c.get("url"), width=c.get("width", 0),
                                   height=c.get("height", 0))
                   for c in candidates if isinstance(c, dict)]
        thumb = m.get("thumbnail_url") or m.get("media_url")
        if not thumb and cand_ns:
            thumb = max(cand_ns,
                        key=lambda c: (c.width or 0) * (c.height or 0)).url
        return SimpleNamespace(
            media_type=m.get("media_type", 1), thumbnail_url=thumb,
            image_versions2=SimpleNamespace(candidates=cand_ns)
            if cand_ns else None)

    def _to_message(self, d, viewer_pk: int, id_to_pk: dict, depth: int = 0):
        if not isinstance(d, dict):
            return None
        raw_uid = d.get("user_id")
        uid = int(raw_uid) if str(raw_uid or "").isdigit() else 0
        if id_to_pk and str(raw_uid) in id_to_pk:
            uid = id_to_pk[str(raw_uid)]
        ts = None
        if d.get("timestamp"):
            try:
                ts = datetime.fromtimestamp(int(d["timestamp"]) / 1_000_000)
            except Exception:
                ts = None
        _iid = str(d.get("item_id") or d.get("id") or "")
        if _iid:
            self._known_item_ids.add(_iid)
        if _iid and d.get("message_id"):
            self._mid_by_item[_iid] = str(d["message_id"])
            self._known_mids.add(str(d["message_id"]))
        reply = None
        if depth == 0 and isinstance(d.get("replied_to_message"), dict):
            reply = self._to_message(d["replied_to_message"], viewer_pk,
                                     id_to_pk, depth + 1)
        visual = d.get("visual_media")
        return SimpleNamespace(
            id=_iid, user_id=uid,
            text=d.get("text"), item_type=d.get("item_type"),
            timestamp=ts, client_context=d.get("client_context"),
            is_sent_by_viewer=(uid == viewer_pk),
            media=self._media_ns(d.get("media")),
            media_share=self._media_ns(d.get("media_share")),
            visual_media=SimpleNamespace(
                media=self._media_ns(visual.get("media")))
            if isinstance(visual, dict) else None,
            reply=reply)

    def _bearer(self) -> str:
        """The session-token Authorization header instagrapi builds
        for the mobile API (verified in its source): Bearer IGT:2:
        + base64 of the session's own ds_user_id/sessionid pair."""
        import base64
        import json as _json
        cookies = self.sock.cookies
        payload = {"ds_user_id": str(cookies.get("ds_user_id")
                                     or self.user_id),
                   "sessionid": cookies.get("sessionid") or "",
                   "should_use_header_over_cookies": True}
        return "Bearer IGT:2:" + base64.b64encode(
            _json.dumps(payload).encode()).decode()

    def inbox_threads(self, limit: int = 20) -> list:
        """Recent inbox threads for Bot 1's !active watcher: each
        entry carries the thread id, title, member usernames by pk,
        and the LATEST item's text + sender pk. Same two-host pattern
        as the thread fetch (mobile host first once it has won).
        Never raises - the watcher treats any failure as "nothing
        new"."""
        import requests
        cookies = {k: v for k, v in self.sock.cookies.items() if v}
        proxies = ({"https": self.sock.proxy, "http": self.sock.proxy}
                   if self.sock.proxy else None)
        params = {"visual_message_return_type": "unseen",
                  "thread_message_limit": 5, "limit": int(limit),
                  "persistentBadging": "true"}

        def via_mobile():
            resp = requests.get(
                "https://i.instagram.com/api/v1/direct_v2/inbox/",
                params=params,
                headers={
                    "User-Agent": "Instagram 449.0.0.52.84 Android "
                                  "(34/14; 480dpi; 1344x2992; "
                                  "Google/google; Pixel 8 Pro; husky; "
                                  "husky; en_US; 1079242191)",
                    "X-IG-App-ID": "936619743392459",
                    "Authorization": self._bearer(),
                    "X-CSRFToken": self.sock.cookies.get("csrftoken", "")},
                cookies=cookies, proxies=proxies,
                timeout=12, allow_redirects=False)
            return resp.json() if resp.status_code == 200 else None

        def via_www():
            resp = requests.get(
                "https://www.instagram.com/api/v1/direct_v2/inbox/",
                params=params, headers=self._web_headers(),
                cookies=cookies, proxies=proxies,
                timeout=12, allow_redirects=False)
            return resp.json() if resp.status_code == 200 else None

        body = None
        order = (via_mobile, via_www) if self._mobile_first \
            else (via_www, via_mobile)
        for fn in order:
            try:
                body = fn()
            except Exception:
                body = None
            if body:
                break
        threads = ((body or {}).get("inbox") or {}).get("threads") or []
        out = []
        for t in threads:
            try:
                users = {}
                for u in t.get("users") or []:
                    if u.get("pk") and u.get("username"):
                        users[int(u["pk"])] = str(u["username"])
                items = t.get("items") or []
                last = items[0] if items else {}
                text = (last.get("text") or "") \
                    if last.get("item_type") == "text" else ""
                out.append(SimpleNamespace(
                    thread_id=int(t.get("thread_id") or 0),
                    title=t.get("thread_title") or "",
                    last_text=text,
                    last_sender=int(last.get("user_id") or 0),
                    users=users))
            except Exception:
                continue
        return out

    def _fetch_thread_json(self, thread_id, amount):
        """Thread JSON from www and the MOBILE host, in whichever
        order last worked (cached per client). www's api/v1 walled
        these (valid, browser-proven) sessions in every costume -
        302, 429 for days, a 404 logged-out page - while the mobile
        host serves them with the Bearer session token (the
        instagrapi recipe, verified in its source). Trying the
        known-dead host first on every poll was pure latency."""
        import requests
        cookies = {k: v for k, v in self.sock.cookies.items() if v}
        proxies = ({"https": self.sock.proxy, "http": self.sock.proxy}
                   if self.sock.proxy else None)
        errors = []

        def via_www():
            resp = requests.get(
                "https://www.instagram.com/api/v1/direct_v2/threads/"
                f"{thread_id}/",
                params={"limit": amount, "thread_message_limit": amount},
                headers=self._web_headers(),
                cookies=cookies, proxies=proxies,
                timeout=12, allow_redirects=False)
            if resp.status_code == 200:
                thread = (resp.json() or {}).get("thread") or {}
                if thread:
                    return thread
                errors.append("www: 200 but no thread in the response")
            else:
                errors.append(
                    f"www: HTTP {resp.status_code}: "
                    + " ".join(resp.text[:120].split()))
            return None

        def via_mobile():
            resp = requests.get(
                "https://i.instagram.com/api/v1/direct_v2/threads/"
                f"{thread_id}/",
                params={"limit": 20, "thread_message_limit": amount},
                headers={
                    "User-Agent": "Instagram 449.0.0.52.84 Android "
                                  "(34/14; 480dpi; 1344x2992; "
                                  "Google/google; Pixel 8 Pro; husky; "
                                  "husky; en_US; 1079242191)",
                    "X-IG-App-ID": "936619743392459",
                    "Authorization": self._bearer(),
                    "X-CSRFToken": self.sock.cookies.get("csrftoken", "")},
                cookies=cookies, proxies=proxies,
                timeout=12, allow_redirects=False)
            if resp.status_code == 200:
                thread = (resp.json() or {}).get("thread") or {}
                if thread:
                    if not self._mobile_fetch_noted:
                        self._mobile_fetch_noted = True
                        print("[ꪹ-᭢-ƙ 🐉] thread fetch works via the "
                              "mobile host (www api/v1 is walled "
                              "for this session)")
                    return thread
                errors.append("mobile: 200 but no thread in response")
            else:
                errors.append(
                    f"mobile: HTTP {resp.status_code}: "
                    + " ".join(resp.text[:120].split()))
            return None

        order = (via_mobile, via_www) if self._mobile_first \
            else (via_www, via_mobile)
        for fn in order:
            try:
                thread = fn()
            except Exception as exc:
                errors.append(f"{fn.__name__}: {exc}")
                thread = None
            if thread:
                self._mobile_first = fn is via_mobile
                return thread
        # One instant retry on the usual host before giving up:
        # most failures are a single dropped or timed-out request,
        # and one retry turns a visible poll failure (and the
        # fail/recover flapping in the terminal) into a hiccup
        # nobody sees.
        time.sleep(0.4)
        try:
            thread = order[0]()
            if thread:
                self._mobile_first = order[0] is via_mobile
                return thread
        except Exception:
            pass
        raise RuntimeError("thread fetch failed - "
                           + " | ".join(errors))

    def direct_thread(self, thread_id, amount: int = 20):
        thread = self._fetch_thread_json(thread_id, amount)
        id_to_pk: dict[str, int] = {}
        meta = self._meta_for(thread_id)
        if thread.get("thread_v2_id"):
            meta["v2"] = str(thread["thread_v2_id"])
        if thread.get("admin_user_ids"):
            meta["admins"] = {str(x) for x in thread["admin_user_ids"]}
        for u in thread.get("users") or []:
            if u.get("username") and u.get("interop_messaging_user_fbid"):
                meta["eimu"][str(u["username"])] = \
                    str(u["interop_messaging_user_fbid"])
        users = []
        for u in thread.get("users") or []:
            if u.get("pk") is None:
                continue
            pk = int(u["pk"])
            users.append(SimpleNamespace(pk=pk,
                                         username=u.get("username") or ""))
            if u.get("username"):
                self._pk_to_username[pk] = u["username"]
            for alt in (u.get("interop_messaging_user_fbid"),
                        u.get("fbid_v2")):
                if alt:
                    id_to_pk[str(alt)] = pk
        viewer = thread.get("viewer_id") or self.user_id
        viewer = int(viewer) if str(viewer).isdigit() else self.user_id
        messages = [self._to_message(it, viewer, id_to_pk)
                    for it in (thread.get("items") or [])]
        return SimpleNamespace(
            id=str(thread.get("id") or thread.get("thread_id") or thread_id),
            users=users, messages=messages, viewer_id=viewer)

    # -- sends ------------------------------------------------------------------------

    def _extract_send_id(self, result, before: set,
                         exclude_ids=frozenset()) -> str | None:
        """Recover the created message's id: from the GraphQL response
        if it carries one (item_id, or the msys message_id - the
        quoted target's own ids are excluded so the chain can never
        hop backwards), else from the realtime echo of our own send."""
        def _dig(obj, key, depth=0):
            if depth > 6:
                return None
            if isinstance(obj, dict):
                v = obj.get(key)
                if v and str(v) not in exclude_ids:
                    return str(v)
                for val in obj.values():
                    found = _dig(val, key, depth + 1)
                    if found:
                        return found
            elif isinstance(obj, list):
                for val in obj:
                    found = _dig(val, key, depth + 1)
                    if found:
                        return found
            return None
        if isinstance(result, dict):
            resp = result.get("response")
            if isinstance(resp, dict):
                found = _dig(resp, "item_id")
                if found:
                    return found
                found = _dig(resp, "message_id")
                if found:
                    self._known_mids.add(found)
                    return found
        # Echo path: first NEW own item id observed after the send.
        # With the socket down there is no echo coming - do not burn
        # the wait; the relay resyncs from a thread fetch instead.
        if not getattr(self, "_socket_live", False):
            return None
        deadline = time.time() + 0.9
        while time.time() < deadline:
            fresh = [i for i in self._own_item_ids if i not in before]
            if fresh:
                return fresh[0]
            time.sleep(0.05)
        return None

    def direct_send(self, text, thread_ids=None, user_ids=None,
                    reply_to_message=None):
        thread_id = str((thread_ids or [0])[0])
        content: dict = {"text": text}
        rid = ""
        if reply_to_message is not None:
            rid = str(getattr(reply_to_message, "id", "") or "")
            if rid:
                if rid in self._known_mids \
                        and rid not in self._known_item_ids:
                    # The target is known by its msys message id only
                    # (recovered from a send response): quote by
                    # message_id, the item-id slot would be wrong.
                    content["quoted"] = {"message": {"message_id": rid}}
                else:
                    quoted: dict = {"key": {"id": rid}}
                    mid = self._mid_by_item.get(rid)
                    if mid:
                        quoted["message"] = {"message_id": mid}
                    content["quoted"] = quoted
        before = set(self._own_item_ids)
        result = self.sock.send_message(thread_id, content)
        if isinstance(result, dict) and result.get("ok") is False:
            raise RuntimeError(str(result.get("error") or result)[:200])
        new_id = self._extract_send_id(
            result, before,
            exclude_ids={rid, self._mid_by_item.get(rid)})
        cc = result.get("client_context") if isinstance(result, dict) else None
        return SimpleNamespace(id=new_id, client_context=cc)

    def direct_send_photo(self, path, user_ids=None, thread_ids=None):
        thread_id = str((thread_ids or [0])[0])
        result = self.sock.send_media(thread_id, str(path), kind="photo")
        if isinstance(result, dict) and result.get("ok") is False:
            raise RuntimeError(str(result.get("error") or result)[:200])
        return SimpleNamespace(id=None)

    def direct_send_reaction(self, thread_id, item_id, emoji="\u2764\ufe0f"):
        tid, iid = str(thread_id), str(item_id)
        mid = self._mid_by_item.get(iid)
        content = {"react": {"key": {"id": iid, "message_id": mid},
                             "text": emoji}}
        # The GraphQL reaction mutation is keyed by message_id
        # (mid.$...); without one, use the socket's edge reaction,
        # which is keyed by item id.
        options = {} if mid else {"transport": "ws"}
        result = self.sock.send_message(tid, content, options)
        if isinstance(result, dict) and result.get("ok") is False:
            raise RuntimeError(str(result.get("error") or result)[:200])
        return True

    # -- GC membership / admin ------------------------------------------------------

    def _username_for(self, uid) -> str:
        username = self._pk_to_username.get(int(uid))
        if not username:
            raise RuntimeError(f"no username known for user id {uid}")
        return username

    # -- group actions on MY meta (library meta is www-walled) ------
    def _meta_for(self, thread_id) -> dict:
        """This thread's captured meta bucket (created empty)."""
        try:
            key = int(thread_id)
        except (TypeError, ValueError):
            key = 0
        meta = self._thread_meta.get(key)
        if meta is None:
            meta = self._thread_meta[key] = {"v2": "", "admins": set(),
                                             "eimu": {}}
        return meta

    def _short_id(self, thread_id):
        v2 = self._meta_for(thread_id).get("v2")
        return v2 or self.sock._short_thread_id(thread_id)

    def _resolve_pk_any(self, username) -> str:
        """username -> pk, walled hosts LAST: (1) the member cache
        built from my own thread fetches, (2) the mobile host,
        (3) the library's www resolver as a final fallback. The old
        order asked www first, so every GC action died at lookup."""
        username = str(username).lstrip("@")
        for pk, name in self._pk_to_username.items():
            if name == username:
                return str(pk)
        pk = self._mobile_pk(username)
        if not pk:
            try:
                from igrapiweb.webapi import resolve_user_id
                found, _user = resolve_user_id(
                    self.sock.cookies, username, proxy=self.sock.proxy)
                pk = str(found) if found else ""
            except Exception:
                pk = ""
        if pk:
            try:
                self._pk_to_username[int(pk)] = username
            except (TypeError, ValueError):
                pass
        return pk

    def _pk_for(self, username) -> str:
        return self._resolve_pk_any(username)

    def _mobile_pk(self, username) -> str:
        """pk lookup on the mobile host (www profile routes are the
        walled ones); the Bearer recipe, same as the thread fetch.
        Two routes: web_profile_info, then the app's own user search
        (topsearch) with an exact-username match."""
        import requests
        cookies = {k: v for k, v in self.sock.cookies.items() if v}
        proxies = ({"https": self.sock.proxy, "http": self.sock.proxy}
                   if self.sock.proxy else None)
        headers = {
            "User-Agent": "Instagram 449.0.0.52.84 Android "
                          "(34/14; 480dpi; 1344x2992; "
                          "Google/google; Pixel 8 Pro; husky; "
                          "husky; en_US; 1079242191)",
            "X-IG-App-ID": "936619743392459",
            "Authorization": self._bearer(),
            "X-CSRFToken": self.sock.cookies.get("csrftoken", "")}
        try:
            resp = requests.get(
                "https://i.instagram.com/api/v1/users/web_profile_info/",
                params={"username": username}, headers=headers,
                cookies=cookies, proxies=proxies,
                timeout=20, allow_redirects=False)
            if resp.status_code == 200:
                pk = str(((resp.json().get("data") or {})
                          .get("user") or {}).get("id") or "")
                if pk:
                    return pk
        except Exception:
            pass
        try:
            resp = requests.get(
                "https://i.instagram.com/api/v1/fbsearch/topsearch_flat/",
                params={"query": username}, headers=headers,
                cookies=cookies, proxies=proxies,
                timeout=20, allow_redirects=False)
            if resp.status_code == 200:
                for entry in resp.json().get("list") or []:
                    user = entry.get("user") or {}
                    if str(user.get("username") or "").lower() \
                            == username.lower() and user.get("pk"):
                        return str(user["pk"])
        except Exception:
            pass
        return ""

    def _gql_reason(self, result) -> str:
        resp = result.get("response") if isinstance(result, dict) else None
        if isinstance(resp, dict):
            for err in resp.get("errors") or []:
                if isinstance(err, dict):
                    msg = err.get("message") or err.get("description") or ""
                    if msg:
                        return str(msg)[:180]
        return str(result)[:180]

    def _member_mutation(self, key, short, variables, event, username):
        result = self.sock._member_mutation(key, short, variables,
                                            event, username)
        if not (isinstance(result, dict) and result.get("ok")):
            raise RuntimeError(self._gql_reason(result))
        return {"ok": True}

    def _require_gc_admin(self, thread_id):
        # Only refuse when I KNOW from a real fetch of THIS GC that
        # this bot is not a GC admin; unknown -> Instagram decides.
        admins = self._meta_for(thread_id).get("admins") or set()
        if admins and str(self.user_id) not in admins:
            raise RuntimeError(
                f"not_admin: @{self.username} is not an admin of this GC")

    def add_group_member(self, thread_id, username):
        username = str(username).lstrip("@")
        pk = self._pk_for(username)
        if not pk:
            raise RuntimeError(f"could not resolve @{username}")
        short = self._short_id(thread_id)
        variables = {"thread_fbid": str(short), "user_igids": [str(pk)]}
        variables.update(getattr(self.sock, "_ADD_PROVIDERS", {}) or {})
        return self._member_mutation("add_member", short, variables,
                                     "participants.add", username)

    def remove_group_member(self, thread_id, username):
        username = str(username).lstrip("@")
        self._require_gc_admin(thread_id)
        pk = self._pk_for(username)
        if not pk:
            raise RuntimeError(f"could not resolve @{username}")
        short = self._short_id(thread_id)
        return self._member_mutation(
            "remove_member", short,
            {"thread_fbid": str(short), "user_igid": str(pk)},
            "participants.remove", username)

    def set_group_admin(self, thread_id, username, admin=True):
        username = str(username).lstrip("@")
        self._require_gc_admin(thread_id)
        eimu = self._meta_for(thread_id)["eimu"].get(username)
        if not eimu:  # another GC's fetch may have seen this member
            for meta in self._thread_meta.values():
                eimu = meta["eimu"].get(username)
                if eimu:
                    break
        if not eimu:
            eimu = self.sock._resolve_eimu(username)
        if not eimu:
            raise RuntimeError(
                f"could not resolve @{username} in this GC "
                "(are they a member?)")
        short = self._short_id(thread_id)
        return self._member_mutation(
            "make_admin" if admin else "remove_admin", short,
            {"thread_fbid": str(short), "user_igids": [str(eimu)]},
            "participants.promote" if admin else "participants.demote",
            username)

    def direct_thread_add_users(self, thread_id, user_ids) -> bool:
        for uid in user_ids or []:
            self.add_group_member(str(thread_id), self._username_for(uid))
        return True

    def direct_thread_update_title(self, thread_id, title) -> bool:
        # rename_group passes its argument RAW as the mutation's
        # thread_fbid - and thread_fbid is the thread's msys (v2) id,
        # the same key every member mutation uses. The legacy id the
        # runner holds is not it (!gcnc live failure, 2026-11-28), so
        # rename by the captured v2 id whenever a fetch provided one.
        target = self._meta_for(thread_id).get("v2") or str(thread_id)
        result = self.sock.rename_group(str(target), title)
        if isinstance(result, dict) and not result.get("ok", True):
            raise RuntimeError(str(result)[:200])
        return True

    def private_request(self, endpoint, data=None, with_signature=True):
        """Routes the runner's direct_v2 calls onto igrapiweb:
        remove_users/ / add_admins/ / remove_admins/ become the web
        group mutations. Anything else is refused loudly."""
        data = data or {}
        ep = str(endpoint).strip("/")
        m = re.match(
            r"direct_v2/threads/([^/]+)/(remove_users|add_admins|remove_admins)/?$",
            ep)
        if m:
            tid, action = m.group(1), m.group(2)
            for uid in json.loads(data.get("user_ids") or "[]"):
                username = self._username_for(uid)
                if action == "remove_users":
                    result = self.remove_group_member(tid, username)
                else:
                    result = self.set_group_admin(
                        tid, username, admin=(action == "add_admins"))
                if isinstance(result, dict) and not result.get("ok", True):
                    raise RuntimeError(str(result)[:200])
            return {"status": "ok"}
        raise RuntimeError(
            f"WebBotClient: unsupported private_request endpoint {endpoint}")

class BotFleet:
    """Numbered bots sharing ONE engine (one brain, one admin list, one
    set of !react targets).

    Fleet v2 (RP, 2026-11-14): EVERY bot holds FULL authority, same as
    Bot 1 - commands, GC actions, repeats. Bot 1 (@virfasmihorfadim1) is the MAIN
    bot: it alone displays the !menu and handles the fleet commands
    (!addbot / !bots / !removebot). Duplicate replies are avoided by a
    fleet-wide CLAIM: the first bot to see a message executes its
    sends/actions; reactions are never claimed, so a !react target's
    message collects a reaction from every live bot."""

    def __init__(self, engine, thread_id: int, poll_seconds: int,
                 active_path: Path | None = None):
        self.engine = engine
        self.thread_id = int(thread_id)
        self.poll_seconds = poll_seconds
        self.bots: list[dict] = []  # {number, username, role, runner}
        self._next_number = 2  # Bot 1 is the main bot; numbers never repeat
        self._claims: dict[str, bool] = {}  # msg ids already executed once
        self._lock = threading.Lock()
        # Multi-GC: the ACTIVE GC set (thread_id -> title). The seed
        # thread is always active; the rest come from active_gcs.json
        # (persisted across restarts) and from !active / !ingc.
        self._active_path = Path(active_path) if active_path else ACTIVE_GCS_FILE
        self._active: dict[int, str] = {int(thread_id): ""}
        self._load_active()
        self._save_active()  # the seed GC is persisted from first run

    # -- active GC set (Multi-GC) ------------------------------------------

    def _load_active(self) -> None:
        try:
            data = json.loads(self._active_path.read_text(encoding="utf-8"))
            for entry in data.get("threads", []):
                if isinstance(entry, dict):
                    tid = int(entry.get("id") or 0)
                    if tid:
                        self._active[tid] = str(entry.get("title") or "")
                elif entry:
                    self._active[int(entry)] = ""
        except Exception:
            pass  # no file yet / bad file -> just the seed GC

    def _save_active(self) -> None:
        try:
            payload = {"threads": [{"id": tid, "title": title}
                                   for tid, title in self._active.items()]}
            self._active_path.write_text(json.dumps(payload, indent=2),
                                         encoding="utf-8")
        except Exception:
            pass  # persistence is best-effort, same as admins

    def active_thread_ids(self) -> list[int]:
        with self._lock:
            return list(self._active.keys())

    def note_title(self, thread_id: int, title: str) -> None:
        if not title:
            return
        with self._lock:
            if self._active.get(int(thread_id)) != title:
                self._active[int(thread_id)] = title
                self._save_active()

    def activate_thread(self, thread_id: int, title: str = "") -> bool:
        """Add a GC to the active set (persisted). True if new. Every
        bot's poll loop picks it up on its next round; a bot that is
        not a member of it skips it cleanly."""
        tid = int(thread_id)
        with self._lock:
            is_new = tid not in self._active
            if is_new or (title and not self._active.get(tid)):
                self._active[tid] = title or self._active.get(tid, "")
                self._save_active()
            return is_new

    def deactivate_thread(self, thread_id: int) -> bool:
        """Remove a GC from the active set (persisted): every bot
        stops polling/sliding there on its next round."""
        tid = int(thread_id)
        with self._lock:
            if tid in self._active:
                del self._active[tid]
                self._save_active()
                return True
            return False

    def activate_gc(self, new_thread_id: int, verify_client) -> str:
        """!ingc: verify Bot 1 can open the GC (membership rule: a
        fetch BY id errors for non-members), then activate it for the
        whole fleet."""
        new_thread_id = int(new_thread_id)
        if new_thread_id in self.active_thread_ids():
            return f"GC {new_thread_id} is already active for the fleet."
        try:
            verify_client.direct_thread(new_thread_id, amount=1)
        except Exception as exc:
            first = str(exc).splitlines()[0][:120] if str(exc) else "error"
            return (f"⚠️ !ingc: can't open GC {new_thread_id} ({first}) - "
                    f"@{BOT_USERNAME} must be a member of it. "
                    "Not activated.")
        self.activate_thread(new_thread_id)
        return (f"✅ GC {new_thread_id} activated - all bots are live "
                "there now (and keep serving the other active GCs).")

    def describe_gcs(self) -> str:
        """!gcs - the active GC list."""
        with self._lock:
            items = list(self._active.items())
        if not items:
            return ("No active GCs right now. Add a bot to a GC and "
                    "type !active there.")
        lines = [f"🗂️ Active GCs ({len(items)}):"]
        for tid, title in items:
            lines.append(f"• {title or 'GC'} — {tid}")
        return "\n".join(lines)

    def claim(self, msg_id: str) -> bool:
        """True for exactly ONE bot per message: that bot executes the
        message's sends/actions. Every other bot skips them (but still
        does its own reaction). Keeps full-authority bots from posting
        duplicate replies."""
        with self._lock:
            if msg_id in self._claims:
                return False
            self._claims[msg_id] = True
            if len(self._claims) > 2000:  # prune so memory stays bounded
                for key in list(self._claims)[:1000]:
                    del self._claims[key]
            return True

    def register_main(self, runner, username: str) -> None:
        with self._lock:
            self.bots.append({"number": 1, "username": username,
                              "role": "main", "runner": runner})

    def add_bot_by_session(self, sessionid: str, thread_id=None) -> str:
        """Log a new bot account in by sessionid and start it. Returns the
        message to post in the GC (success or the exact failure).
        thread_id = the GC the !addbot command came from (Multi-GC:
        membership is proven against THAT GC, not only the seed)."""
        try:
            client, username = build_client(sessionid)
        except SystemExit as exc:
            return f"⚠️ !addbot failed: {exc}"
        except Exception as exc:
            first = str(exc).splitlines()[0][:120] if str(exc) else exc.__class__.__name__
            return f"⚠️ !addbot failed - that sessionid didn't log in ({first})."
        return self.add_client(client, username, thread_id=thread_id)

    def add_client(self, client, username: str, thread_id=None) -> str:
        with self._lock:
            if any(b["username"].lower() == username.lower() for b in self.bots):
                return f"⚠️ @{username} is already running as a bot in this GC."
            number = self._next_number
            self._next_number += 1
        runner = OnlineRunner(self.engine, client, self.thread_id,
                              poll_seconds=self.poll_seconds, role="full",
                              fleet=self, bot_label=f"Bot {number} (@{username})",
                              start_delay=((number - 1) % 4) * 0.35)
        # The account must actually be a member of this GC, or it can't
        # see the messages it is supposed to react to.
        # Membership proof, third attempt (2026-11-14) - keep it SIMPLE,
        # two stricter versions already false-refused a real member:
        #  v1 checked "viewer in thread.users" - but Instagram lists the
        #     OTHER participants there; nobody is in their own list.
        #  v2 checked "thread.id == the GC id" - but Instagram Direct has
        #     two id systems (legacy thread id vs msys thread fbid), and
        #     the same GC can report a different id number to a different
        #     member's client (@cashnhoe hit exactly this).
        # What actually proves membership: direct_thread() is a fetch BY
        # id - Instagram returns this thread to members and ERRORS for
        # non-members; it never silently substitutes another thread. So:
        # opens fine + has participants/messages = member. Accept.
        # Multi-GC (2026-11-28): prove membership against the GC the
        # !addbot command came from when known - checking only the
        # seed GC false-refused members of other active GCs. The new
        # runner still polls every active GC and skips the ones this
        # account cannot open, so one proven GC is enough to join.
        check_tid = thread_id or self.thread_id
        try:
            thread = client.direct_thread(check_tid, amount=1)
            users = getattr(thread, "users", []) or []
            messages = getattr(thread, "messages", []) or []
            print(f"[ꪹ-᭢-ƙ 🐉] addbot check @{username}: opened thread "
                  f"id={getattr(thread, 'id', '?')} (GC id {check_tid}), "
                  f"{len(users)} users, {len(messages)} messages")
            if not users and not messages:
                return (f"⚠️ @{username} is not a member of this GC - add them "
                        "to the group first, then !addbot again.")
        except Exception as exc:
            first = str(exc).splitlines()[0][:120] if str(exc) else exc.__class__.__name__
            return (f"⚠️ !addbot: @{username} can't open this GC ({first}). "
                    "Are they a member of the group?")
        with self._lock:
            self.bots.append({"number": number, "username": username,
                              "role": "full", "runner": runner})
        threading.Thread(target=runner.run_forever, daemon=True,
                         name=f"bot-{number}").start()
        return (f"✅ Bot {number} added: @{username} is now LIVE in this GC with "
                f"FULL authority - same as Bot 1 (commands, GC actions, "
                f"reactions). Only the !menu display stays Bot 1-only.\n"
                "⚠️ Note: that sessionid was posted in this GC, where every "
                "member can see it - and a sessionid is a full login key. "
                "Prefer adding bots at startup (hidden prompt) and treat "
                "this account's session as exposed.")

    def describe(self) -> str:
        lines = ["🤖 Bots live in this GC:"]
        with self._lock:
            bots = sorted(self.bots, key=lambda b: b["number"])
        for b in bots:
            tag = "MAIN — full authority" if b["role"] == "main" else "full authority"
            lines.append(f"Bot {b['number']}: @{b['username']} — {tag}")
        return "\n".join(lines)

    def remove_bot(self, number: int) -> str:
        if number == 1:
            return (f"Bot 1 is the main bot (@{BOT_USERNAME}) - it can't be "
                    "removed. Stop the whole program to stop it.")
        with self._lock:
            for b in list(self.bots):
                if b["number"] == number and b["role"] != "main":
                    b["runner"].stop()
                    self.bots.remove(b)
                    return f"✅ Bot {number} (@{b['username']}) stopped and removed."
        return f"⚠️ No bot with number {number}. Type !bots to see the list."


# ---------------------------------------------------------------------------
# Offline self-test with a fake client (no network, no real session)
# ---------------------------------------------------------------------------

class _FakeMsg:
    def __init__(self, mid, user_id, text, own=False, reply=None, media=None):
        self.id, self.user_id, self.text = mid, user_id, text
        self.is_sent_by_viewer = own
        self.reply, self.media = reply, media


class _FakeUserInfo:
    def __init__(self, username):
        self.username = username
        self.profile_pic_url_hd = f"https://example.com/{username}_hd.jpg"
        self.profile_pic_url = f"https://example.com/{username}.jpg"


class _FakeUser:
    def __init__(self, pk, username):
        self.pk, self.username = pk, username


class _FakeThread:
    def __init__(self, messages, users):
        self.messages, self.users = messages, users
        self.id = "987654321"


class FakeClient:
    """Records sends/reactions instead of touching Instagram."""
    def __init__(self):
        self.sent: list[tuple[str, list]] = []
        self.reactions: list[tuple[int, int, str]] = []
        self.added: list = []
        self.private_calls: list = []
        self.users = [_FakeUser(1, "irwnks"), _FakeUser(2, "friend1")]
        self.inbox: list[_FakeMsg] = []
        # Multi-GC test hooks: per-thread inboxes (when non-empty,
        # direct_thread serves from these) + the watcher's inbox list.
        self.inboxes: dict[int, list] = {}
        self.fake_inbox_threads: list = []

    def direct_thread(self, thread_id, amount=20):
        if self.inboxes:
            msgs = self.inboxes.get(int(thread_id), [])
            return _FakeThread(list(reversed(msgs[-amount:])), self.users)
        return _FakeThread(list(reversed(self.inbox[-amount:])), self.users)

    def inbox_threads(self, limit=20):
        return list(self.fake_inbox_threads)

    def direct_send(self, text, thread_ids=None, reply_to_message=None):
        self.sent.append((text, thread_ids))
        if reply_to_message is not None:
            self.__dict__.setdefault("reply_sends", []).append(
                (text, str(getattr(reply_to_message, "id", ""))))
        return _FakeMsg(f"bot{len(self.sent)}", 99, text, own=True)

    def direct_send_reaction(self, thread_id, message_id, emoji="❤️"):
        self.reactions.append((thread_id, message_id, emoji))
        return True

    def user_id_from_username(self, username):
        return {"irwnks": 1, "friend1": 2, "newmember": 3, "baduser": 4}[username]

    def direct_thread_add_users(self, thread_id, user_ids):
        self.__dict__.setdefault("added", []).append((thread_id, list(user_ids)))
        return True

    def private_request(self, endpoint, data=None, with_signature=True):
        self.__dict__.setdefault("private_calls", []).append((endpoint, data))
        return {"status": "ok"}

    def direct_thread_update_title(self, thread_id, title):
        self.__dict__.setdefault("title_calls", []).append((thread_id, title))
        return True

    def user_info_by_username(self, username):
        return _FakeUserInfo(username)

    def direct_send_photo(self, path, user_ids=None, thread_ids=None):
        self.__dict__.setdefault("photo_sends", []).append((str(path), thread_ids))
        return _FakeMsg("photobot", 99, None, own=True)


def run_self_test() -> int:
    global SEND_DELAY_SECONDS
    SEND_DELAY_SECONDS = 0  # don't actually sleep in tests
    import tempfile
    failures = []

    def check(name, ok):
        print(f"{'PASS' if ok else 'FAIL'}: {name}")
        if not ok:
            failures.append(name)

    # Thread id extraction: raw id and full link.
    check("thread id from raw number", extract_thread_id("987654321") == 987654321)
    check("thread id from GC link",
          extract_thread_id("https://www.instagram.com/direct/t/987654321/") == 987654321)
    try:
        extract_thread_id("not-a-thread")
        check("bad thread value rejected", False)
    except ValueError:
        check("bad thread value rejected", True)

    # Missing sessionid is an error with safe instructions, not a crash.
    os.environ.pop("IG_SESSIONID", None)
    try:
        read_sessionid(None)
        check("missing sessionid rejected", False)
    except ValueError as exc:
        check("missing sessionid rejected", "Never paste it in a chat" in str(exc))

    engine = UserbotEngine(admins_path=Path(tempfile.mkdtemp()) / "admins.json")
    fake = FakeClient()
    runner = OnlineRunner(engine, fake, thread_id=987654321, poll_seconds=5)

    # Baseline: history is swallowed, nothing sent.
    fake.inbox.append(_FakeMsg("1000", 1, "!ping"))
    runner.poll_once()
    check("baseline history produces no sends", fake.sent == [])

    # Admin command in the thread -> bot sends the reply to that thread.
    fake.inbox.append(_FakeMsg("1001", 1, "!ping"))
    runner.poll_once()
    check("live !ping -> this bot's speed line sent to the GC thread",
          any(t.startswith("bot ") and "ms" in t and ids == [987654321]
              for t, ids in fake.sent))

    # React toggle -> next message from the target gets a reaction call.
    fake.inbox.append(_FakeMsg("1002", 1, "!react 😂 @friend1"))
    runner.poll_once()
    fake.sent.clear()
    fake.inbox.append(_FakeMsg("1003", 2, "lol"))
    runner.poll_once()
    check("live reaction sent for target's message",
          bool(fake.reactions) and fake.reactions[0][0] == 987654321
          and fake.reactions[0][1] == 1003 and fake.reactions[0][2] == "😂")

    # !slideon: the locked text is slid onto EVERY message of the
    # target user; !slideoff stops it.
    slides: list = []
    _orig_send = fake.direct_send
    def _rec_send(text, thread_ids=None, reply_to_message=None):
        slides.append((text, getattr(reply_to_message, "id", None)))
        return _orig_send(text, thread_ids=thread_ids,
                          reply_to_message=reply_to_message)
    fake.direct_send = _rec_send
    fake.inbox.append(_FakeMsg("1050", 1, "!slideon @friend1 sher agya"))
    runner.poll_once()
    fake.inbox.append(_FakeMsg("1051", 2, "anything at all"))
    runner.poll_once()
    check("live !slideon slides the locked text on the target's message",
          ("sher agya", "1051") in slides)
    fake.inbox.append(_FakeMsg("1052", 1, "!slideoff @friend1"))
    runner.poll_once()
    slides.clear()
    fake.inbox.append(_FakeMsg("1053", 2, "hello again"))
    runner.poll_once()
    check("live !slideoff stops the slide lock",
          not any(t == "sher agya" for t, _ in slides))
    fake.direct_send = _orig_send

    # Slide-locked messages jump the poll queue: even with an admin
    # command (with its own send) ahead of the target's message in
    # the same poll, the slide goes out FIRST (the ~3s lag fix).
    fake.inbox.append(_FakeMsg("1060", 1, "!slideon @friend1 locked!"))
    runner.poll_once()
    fake.sent.clear()
    fake.inbox.append(_FakeMsg("1061", 1, "!say first-in-line"))
    fake.inbox.append(_FakeMsg("1062", 2, "target speaks"))
    runner.poll_once()
    _texts = [t for t, _ in fake.sent]
    check("slide lock jumps the queue (no waiting behind other sends)",
          "locked!" in _texts and "first-in-line" in _texts
          and _texts.index("locked!") < _texts.index("first-in-line"))
    fake.inbox.append(_FakeMsg("1063", 1, "!slideoff @friend1"))
    runner.poll_once()

    # Non-admin commands are IGNORED live (all commands admin-only now).
    fake.sent.clear()
    fake.inbox.append(_FakeMsg("1004", 2, "!say hello"))
    runner.poll_once()
    check("non-admin !say ignored live (nothing sent)", fake.sent == [])

    # GC management live: !add (verified method), !kick (private endpoint).
    fake.inbox.append(_FakeMsg("1006", 1, "!add @newmember"))
    runner.poll_once()
    check("live !add calls direct_thread_add_users for the right thread/user",
          fake.added == [(987654321, [3])])
    fake.inbox.append(_FakeMsg("1007", 1, "!kick @baduser"))
    runner.poll_once()
    check("live !kick calls the remove_users (plural) thread endpoint",
          any(ep.endswith("/remove_users/") for ep, _ in fake.private_calls))
    check("live !kick sends user_ids as a JSON list like add_user does",
          any(json.loads(d.get("user_ids", "[]")) == ["4"]
              for ep, d in fake.private_calls if ep.endswith("/remove_users/")))
    fake.inbox.append(_FakeMsg("1008", 1, "!giveadmin @friend1"))
    runner.poll_once()
    check("live !giveadmin calls the add_admins thread endpoint",
          any(ep.endswith("/add_admins/") for ep, _ in fake.private_calls))
    check("live !giveadmin sends user_ids as a JSON list like add_user does",
          any(json.loads(d.get("user_ids", "[]")) == ["2"]
              for ep, d in fake.private_calls if ep.endswith("/add_admins/")))
    fake.inbox.append(_FakeMsg("1009", 1, "!removeadmin @friend1"))
    runner.poll_once()
    check("live !removeadmin calls the remove_admins thread endpoint",
          any(ep.endswith("/remove_admins/") for ep, _ in fake.private_calls))

    # !gcnc: verified instagrapi title update.
    fake.inbox.append(_FakeMsg("1010", 1, "!gcnc Sher GC"))
    runner.poll_once()
    check("live !gcnc renames the GC via direct_thread_update_title",
          getattr(fake, "title_calls", []) == [(987654321, "Sher GC")]
          and any("Group name changed" in t for t, _ in fake.sent))
    # !showpfp: fetch the pfp (download stubbed) and send it as a photo.
    runner._download_image = lambda url, name: Path("/tmp/fake_pfp.jpg")
    fake.inbox.append(_FakeMsg("1011", 1, "!showpfp @friend1"))
    runner.poll_once()
    check("live !showpfp sends the fetched profile photo into the GC",
          bool(getattr(fake, "photo_sends", []))
          and any("profile photo" in t for t, _ in fake.sent))
    # ---- !dsay v2: ms interval, slide-replies, every bot, !stop ---------
    check("dsay interval is milliseconds now", 0 < DSAY_INTERVAL_MS < 1000)
    d1 = engine.handle("irwnks", "!dsay sher")
    task1 = next(a for a in d1 if a["type"] == "repeat_task")
    d2 = engine.handle("irwnks", "!dsay sher")
    task2 = next(a for a in d2 if a["type"] == "repeat_task")
    check("dsay: a second bot joins the SAME run (no competing loop)",
          task1["run_id"] == task2["run_id"] == engine.dsay_run_id
          and not any(a["type"] == "send" for a in d2))
    # Drive a short loop manually: 3 sends, fast interval, slides expected.
    fake.sent.clear()
    fake.reactions.clear()
    if hasattr(fake, "reply_sends"):
        fake.reply_sends.clear()
    fake.inbox.append(_FakeMsg("3001", 2, "target practice"))
    task1 = dict(task1, max_sends=3, interval_seconds=0.05)
    runner.start_dsay_loop(task1)
    import time as _time
    _time.sleep(0.6)
    sher = [t for t, _ in fake.sent if t == "sher"]
    check("dsay loop sends the text repeatedly", len(sher) == 3)
    check("dsay sends SLIDE on the newest message",
          len(getattr(fake, "reply_sends", [])) == 3
          and fake.reply_sends[0][1] == "3001")
    # !stop (via any bot's engine call) halts a running loop fleet-wide.
    d3 = engine.handle("irwnks", "!dsay again")
    task3 = dict(next(a for a in d3 if a["type"] == "repeat_task"),
                 max_sends=50, interval_seconds=0.1)
    runner.start_dsay_loop(task3)
    _time.sleep(0.35)
    engine.handle("irwnks", "!stop")
    count_at_stop = sum(1 for t, _ in fake.sent if t == "again")
    _time.sleep(0.45)
    check("dsay: !stop halts the loop (all bots watch the run id)",
          1 <= count_at_stop <= 5
          and sum(1 for t, _ in fake.sent if t == "again") == count_at_stop)
    # Image downloads prefer the bot's authenticated session.
    runner.__dict__.pop("_download_image", None)  # undo showpfp stub
    import types as _t2
    fake.private = _t2.SimpleNamespace(
        get=lambda url, timeout=30: _t2.SimpleNamespace(content=b"IMGDATA"))
    got = runner._download_image("https://example.com/x.jpg", "_test_dl.jpg")
    check("image download uses the logged-in session first",
          got.read_bytes() == b"IMGDATA")
    got.unlink()
    del fake.private

    # ---- !sliderply RELAY: polls note the head, the relay hops ---------
    on = engine.handle("irwnks", "!sliderply sher aa gaya")
    check("sliderply: owner turns it ON with a text",
          engine.slider_text == "sher aa gaya"
          and any(a["type"] == "send" and "ON" in a["text"] for a in on))
    fleet_s = BotFleet(engine, thread_id=987654321, poll_seconds=3,
                       active_path=Path(tempfile.mkdtemp()) / "active_gcs.json")
    r_main = OnlineRunner(engine, fake, thread_id=987654321,
                          poll_seconds=3, role="main", fleet=fleet_s)
    fleet_s.register_main(r_main, "virfasmihorfadim1")
    fakeB = FakeClient()
    fakeB.users = [_FakeUser(1, "irwnks"), _FakeUser(2, "friend1"),
                   _FakeUser(7, "workerbot"), _FakeUser(8, "virfasmihorfadim1")]
    fake.users.append(_FakeUser(7, "workerbot"))
    r_b = OnlineRunner(engine, fakeB, thread_id=987654321,
                       poll_seconds=3, role="full", fleet=fleet_s)
    fleet_s.bots.append({"number": 2, "username": "workerbot",
                         "role": "full", "runner": r_b})
    r_main.poll_once()  # baselines
    r_b.poll_once()
    fake.inbox.append(_FakeMsg("4001", 2, "hi"))
    fakeB.inbox.append(_FakeMsg("4001", 2, "hi"))
    r_main.poll_once()
    r_b.poll_once()
    check("relay: a poll notes the human message as the chain head",
          engine.chain_item_id == "4001")
    r_main._relay_tick()  # Bot 1's turn: slides on the human message
    head_a = engine.chain_item_id
    r_b._relay_tick()     # Bot 2's turn: slides on Bot 1's slide
    head_b = engine.chain_item_id
    check("relay: hops rotate Bot 1 -> Bot 2, each on the previous slide",
          ("sher aa gaya", "4001") in getattr(fake, "reply_sends", [])
          and ("sher aa gaya", head_a) in getattr(fakeB, "reply_sends", [])
          and head_a != "4001" and head_b not in ("4001", head_a))
    r_main._relay_tick()       # turn passes back to Bot 1
    check("relay: the chain continues Bot 2 -> Bot 1 on Bot 2's slide",
          ("sher aa gaya", head_b) in getattr(fake, "reply_sends", []))
    fakeB.inbox.append(_FakeMsg("4003", 2, "!ping"))
    r_b.poll_once()
    check("relay: command messages never become the chain head",
          engine.chain_item_id != "4003"
          and not any(mid == "4003" for _, mid in
                      getattr(fakeB, "reply_sends", [])))
    import types as _t3
    fakeB.inbox.append(_FakeMsg("4004", 2, None,
                                media=_t3.SimpleNamespace(
                                    media_type=1, thumbnail_url="https://e/x.jpg")))
    r_b.poll_once()
    r_b._relay_tick()  # Bot 2's turn in the rotation
    check("relay: media messages become the head and get slid on",
          engine.chain_item_id != "4004"
          and ("sher aa gaya", "4004") in getattr(fakeB, "reply_sends", []))
    engine.handle("irwnks", "!sliderply off")
    slides_now = (len(getattr(fake, "reply_sends", []))
                  + len(getattr(fakeB, "reply_sends", [])))
    fakeB.inbox.append(_FakeMsg("4005", 2, "still here?"))
    r_b.poll_once()
    r_main._relay_tick()
    r_b._relay_tick()
    check("relay: OFF means no hops and no noting",
          engine.slider_text is None
          and engine.chain_item_id != "4005"
          and (len(getattr(fake, "reply_sends", []))
               + len(getattr(fakeB, "reply_sends", []))) == slides_now)
    # Self-start: slider back ON with the chain headless (fresh start),
    # GC quiet - a poll seeds the head from the newest message and the
    # relay takes it from there.
    engine.handle("irwnks", "!sliderply sher aa gaya")
    engine.chain_item_id = None
    r_b.poll_once()
    r_main._relay_tick()
    check("relay: quiet GC - a poll seeds the head, the relay self-starts",
          ("sher aa gaya", "4005") in getattr(fake, "reply_sends", [])
          or ("sher aa gaya", "4005") in getattr(fakeB, "reply_sends", []))
    engine.handle("irwnks", "!sliderply off")

    # ---- stop latency: stops jump the queue, slides are capped ----------
    # Regression (live report 2026-11-17): during a slide flood the off
    # command sat behind a queue of chain messages and took ~2 minutes.
    engine.handle("irwnks", "!sliderply sher")
    fakeC = FakeClient()
    r_c = OnlineRunner(engine, fakeC, thread_id=987654321,
                       poll_seconds=3, role="main")
    r_c.poll_once()  # baseline
    for i in range(5):
        fakeC.inbox.append(_FakeMsg(f"500{i}", 2, f"chain {i}"))
    fakeC.inbox.append(_FakeMsg("5009", 1, "!sliderply off"))
    r_c.poll_once()
    check("stop fix: !sliderply off jumps the queue - zero slides first",
          engine.slider_text is None
          and getattr(fakeC, "reply_sends", []) == [])
    # Max-speed relay (RP 2026-11-19): NO turns, NO pacing - a lone
    # bot chains on its OWN slides via the send-response ids, and the
    # next hop fires the moment the previous send returns.
    engine.handle("irwnks", "!sliderply sher")
    engine.chain_item_id = None
    fakeC.inbox.append(_FakeMsg("60000", 2, "flood"))
    r_c.poll_once()
    r_c._relay_tick()
    first_head = engine.chain_item_id
    r_c._relay_tick()  # immediately again: must hop, no interval gate
    check("relay: hops are immediate - no pacing between sends",
          getattr(fakeC, "reply_sends", [])[:1] == [("sher", "60000")]
          and ("sher", first_head) in getattr(fakeC, "reply_sends", [])
          and engine.chain_item_id != first_head)
    engine.handle("irwnks", "!sliderply off")

    # ---- Relay halt on repeated failure ----------------------------------
    # Live lesson (JS edition, 2026-11-18): every send failed with the
    # same directThread error, repeated dozens of times - the loop never
    # stopped. Now 5 consecutive failed hops halt the slider fleet-wide
    # and report once on the terminal (RP alone, never into the GC).
    class _FailingClient(FakeClient):
        def __init__(self):
            super().__init__()
            self.send_attempts = 0

        def direct_send(self, text, thread_ids=None, reply_to_message=None):
            self.send_attempts += 1
            raise RuntimeError(
                "Cannot read properties of undefined (reading 'directThread')")

    engine.handle("irwnks", "!sliderply sher")
    engine.chain_item_id = None
    fakeF = _FailingClient()
    r_f = OnlineRunner(engine, fakeF, thread_id=987654321,
                       poll_seconds=3, role="main")
    r_f.poll_once()  # baseline
    fakeF.inbox.append(_FakeMsg("70000", 2, "flood"))
    r_f.poll_once()  # notes the head
    for _ in range(RELAY_MAX_CONSECUTIVE_FAILURES - 1):
        r_f._relay_tick()
    check("relay halt: 4 failed hops in a row - slider still ON",
          engine.slider_text == "sher"
          and engine.chain_item_id == "70000")
    r_f._relay_tick()  # 5th consecutive failure -> halt
    check("relay halt: 5th consecutive failed hop turns slider OFF",
          engine.slider_text is None and engine.chain_item_id is None)
    check("relay halt: no more send attempts once halted",
          fakeF.send_attempts == 2 * RELAY_MAX_CONSECUTIVE_FAILURES
          and r_f._relay_tick() is False
          and fakeF.send_attempts == 2 * RELAY_MAX_CONSECUTIVE_FAILURES)
    # A successful hop resets the streak: 4 failures, one good hop, then
    # failures need a fresh 5 to halt.
    engine.handle("irwnks", "!sliderply sher")
    engine.chain_item_id = None
    fakeF2 = _FailingClient()
    r_f2 = OnlineRunner(engine, fakeF2, thread_id=987654321,
                        poll_seconds=3, role="main")
    r_f2.poll_once()  # baseline
    fakeF2.inbox.append(_FakeMsg("70001", 2, "flood"))
    r_f2.poll_once()
    for _ in range(RELAY_MAX_CONSECUTIVE_FAILURES - 1):
        r_f2._relay_tick()
    fake_ok = FakeClient()
    fake_ok.inbox = fakeF2.inbox
    r_f2.client = fake_ok
    check("relay halt: a successful hop resets the failure streak",
          r_f2._relay_tick() is True and engine.slider_text == "sher")
    r_f2.client = fakeF2
    engine.chain_item_id = "70001"  # head the failing client can find
    for _ in range(RELAY_MAX_CONSECUTIVE_FAILURES - 1):
        r_f2._relay_tick()
    check("relay halt: streak reset means 4 fresh failures don't halt",
          engine.slider_text == "sher")
    r_f2._relay_tick()
    check("relay halt: 5 fresh failures after the reset halt again",
          engine.slider_text is None)
    engine.handle("irwnks", "!sliderply off")

    # ---- Multi-bot fleet -------------------------------------------------
    worker = FakeClient()
    fleet = BotFleet(engine, thread_id=987654321, poll_seconds=3,
                     active_path=Path(tempfile.mkdtemp()) / "active_gcs.json")
    fleet.register_main(runner, "virfasmihorfadim1")
    runner.fleet = fleet  # the self-test's main runner joins the fleet
    msg = fleet.add_client(worker, "workerbot")
    check("fleet: Bot 2 added with FULL authority",
          msg.startswith("✅ Bot 2 added") and "FULL authority" in msg)
    check("fleet: duplicate bot refused",
          "already running" in fleet.add_client(worker, "workerbot"))
    check("fleet: !bots list shows Bot 1 + Bot 2, both full authority",
          "Bot 1" in fleet.describe() and "Bot 2" in fleet.describe()
          and "workerbot" in fleet.describe()
          and "full authority" in fleet.describe())
    # Fleet v2 behaviour, driven on a manually built full-authority
    # runner (add_client's own runner has a background loop; separate
    # fake keeps these checks deterministic).
    worker2 = FakeClient()
    full = OnlineRunner(engine, worker2, thread_id=987654321,
                        poll_seconds=3, role="full", fleet=fleet)
    full.poll_once()  # baseline
    worker2.inbox.append(_FakeMsg("2001", 2, "lol again"))
    full.poll_once()
    check("fleet: Bot 2 reacts to the shared !react target",
          bool(worker2.reactions) and worker2.reactions[-1][1] == 2001)
    # The SAME command delivered to both bots: the first to poll executes
    # it, the other must not duplicate the reply (fleet claim).
    fake.inbox.append(_FakeMsg("2003", 1, "!time"))
    worker2.inbox.append(_FakeMsg("2003", 1, "!time"))
    main_time_before = sum(1 for t, _ in fake.sent if "🕒" in t)
    full.poll_once()    # Bot 2 polls first -> Bot 2 answers
    runner.poll_once()  # Bot 1 sees the same message id afterwards
    check("fleet: one command, exactly one execution across the fleet",
          sum(1 for t, _ in worker2.sent if "🕒" in t) == 1
          and sum(1 for t, _ in fake.sent if "🕒" in t) == main_time_before)
    # !ping is the exception: EVERY bot reports its own speed line.
    fake.inbox.append(_FakeMsg("2005", 1, "!ping"))
    worker2.inbox.append(_FakeMsg("2005", 1, "!ping"))
    full.poll_once()
    runner.poll_once()
    check("fleet: !ping -> every bot reports its own speed",
          any(t.startswith("bot ") for t, _ in worker2.sent)
          and any(t.startswith("bot ") for t, _ in fake.sent))
    # !menu is Bot 1-only even though every bot is full authority.
    fake.inbox.append(_FakeMsg("2004", 1, "!menu"))
    worker2.inbox.append(_FakeMsg("2004", 1, "!menu"))
    full.poll_once()
    runner.poll_once()
    check("fleet: !menu is displayed by Bot 1 only",
          any("SYSTEM INFORMATION" in t for t, _ in fake.sent)
          and not any("SYSTEM INFORMATION" in t for t, _ in worker2.sent))
    # Fleet commands through Bot 1: non-owner is consumed silently, owner
    # gets the list, !addbot is routed to the fleet.
    sent_before = len(fake.sent)
    check("fleet: non-owner !bots is consumed silently",
          runner._fleet_command("friend1", "!bots") is True
          and len(fake.sent) == sent_before)
    check("fleet: owner !bots replies with the list",
          runner._fleet_command("irwnks", "!bots") is True
          and any("Bots live in this GC" in t for t, _ in fake.sent))
    fleet.add_bot_by_session = lambda sid, tid=None: "stub: bot added"
    check("fleet: owner !addbot routes the sessionid to the fleet",
          runner._fleet_command("irwnks", "!addbot SOMESessionID") is True
          and any("stub: bot added" in t for t, _ in fake.sent))
    # !ingc (Multi-GC): activates that GC for the whole fleet from
    # its link; the fleet keeps serving the GCs it already had.
    check("fleet: owner !ingc activates the new GC for every bot",
          runner._fleet_command(
              "irwnks",
              "!ingc https://www.instagram.com/direct/t/555666777/",
              987654321) is True
          and 555666777 in fleet.active_thread_ids()
          and 987654321 in fleet.active_thread_ids()
          and any("activated" in t for t, _ in fake.sent)
          and any(ids == [555666777] and "bots are here" in t
                  for t, ids in fake.sent))
    _orig_dt = fake.direct_thread
    def _dt(thread_id, amount=20):
        if int(thread_id) == 999999:
            raise RuntimeError("thread fetch HTTP 404")
        return _orig_dt(thread_id, amount=amount)
    fake.direct_thread = _dt
    check("fleet: !ingc to a GC the bot can't open is refused, not activated",
          runner._fleet_command("irwnks", "!ingc 999999", 987654321) is True
          and 999999 not in fleet.active_thread_ids())
    fake.direct_thread = _orig_dt
    fleet.deactivate_thread(555666777)  # tidy: seed GC only from here
    check("fleet: Bot 1 cannot be removed",
          "main bot" in fleet.remove_bot(1))
    check("fleet: Bot 2 removed cleanly",
          fleet.remove_bot(2).startswith("✅ Bot 2"))
    check("fleet: list after removal has no Bot 2",
          "Bot 2" not in fleet.describe())
    # Regression (live bug 2026-11-14): the added account's OWN pk is
    # never inside its own thread.users list - it must still be added.
    worker3 = FakeClient()
    worker3.user_id = 777  # cashnhoe-style: not among users [1, 2]
    msg3 = fleet.add_client(worker3, "cashnhoe")
    check("fleet: member whose pk is not in own users list is added (Bot 3)",
          msg3.startswith("✅ Bot 3 added"))
    fleet.remove_bot(3)

    class _OtherIdClient(FakeClient):
        def direct_thread(self, thread_id, amount=20):
            t = super().direct_thread(thread_id, amount=amount)
            t.id = "555000111222"  # msys-style id != legacy GC id
            return t
    msg5 = fleet.add_client(_OtherIdClient(), "otherid")
    check("fleet: member with a different thread-id representation is added",
          msg5.startswith("✅") and "added" in msg5)
    fleet.remove_bot(4 if "Bot 4" in msg5 else 3)

    class _NoAccessClient(FakeClient):
        def direct_thread(self, thread_id, amount=20):
            raise RuntimeError("403 not authorized for this thread")
    msg4 = fleet.add_client(_NoAccessClient(), "outsider")
    check("fleet: account that cannot open the GC is refused",
          "can't open this GC" in msg4)

    class _SeedBlindClient(FakeClient):
        def direct_thread(self, thread_id, amount=20):
            if int(thread_id) == 987654321:
                raise RuntimeError("thread fetch HTTP 404")
            return super().direct_thread(thread_id, amount=amount)
    msg6 = fleet.add_client(_SeedBlindClient(), "seedblind",
                            thread_id=555000)
    check("fleet: !addbot verifies the GC the command came from, "
          "not only the seed GC",
          msg6.startswith("✅") and "added" in msg6)
    if "Bot " in msg6:
        fleet.remove_bot(int(msg6.split("Bot ")[1].split(" ")[0]))
    check("default poll is 1s, floor 0.5s (bullet speed)",
          DEFAULT_POLL_SECONDS == 1 and MIN_POLL_SECONDS == 0.5)
    check("session section: empty by default (prompts still work)",
          configured_sessions() == [])
    globals()["SESSION_IDS"] = ["  abc123  ", "", "def456"]
    check("session section: pasted ids are picked up cleaned",
          configured_sessions() == ["abc123", "def456"])
    globals()["SESSION_IDS"] = [""]

    # Bot's own messages are ignored (no self-reply loop).
    fake.sent.clear()
    fake.inbox.append(_FakeMsg("1005", 99, "!ping", own=True))
    runner.poll_once()
    check("bot's own messages ignored", fake.sent == [])

    # ---- sudo system (RP 2026-11-18) --------------------------------
    def _stexts(acts):
        return [a["text"] for a in acts if a["type"] == "send"]
    _tmp3 = Path(tempfile.mkdtemp())
    eng3 = UserbotEngine(admins_path=_tmp3 / "a3.json",
                         welcome_path=_tmp3 / "w3.json",
                         sudo_path=_tmp3 / "s3.json")
    check("sudo: stranger blocked before grant",
          eng3.handle("sudouser", "!ping") == [])
    out = _stexts(eng3.handle("irwnks", "!sudo @sudouser"))
    check("sudo: owner grants sudo", any("SUDO access" in t for t in out))
    check("sudo: file persisted", (_tmp3 / "s3.json").exists())
    out = _stexts(eng3.handle("sudouser", "!time"))
    check("sudo: sudo user can use commands", "🕒" in " ".join(out))
    check("sudo: sudo user still blocked from owner-only",
          eng3.handle("sudouser", "!addadmin @someone") == [])
    check("sudo: sudo user cannot grant sudo",
          eng3.handle("sudouser", "!sudo @other") == [])
    check("sudo: owner protected from unsudo",
          any("owner" in t for t in
              _stexts(eng3.handle("irwnks", "!unsudo @irwnks"))))
    out = _stexts(eng3.handle("irwnks", "!unsudo @sudouser"))
    check("sudo: owner revokes sudo", any("removed" in t for t in out))
    check("sudo: revoked user blocked again",
          eng3.handle("sudouser", "!ping") == [])

    # ---- Multi-GC: activation, isolation, deactivation ------------------
    engM = UserbotEngine(admins_path=Path(tempfile.mkdtemp()) / "a.json")
    fakeM = FakeClient()
    fleetM = BotFleet(engM, thread_id=111111, poll_seconds=3,
                      active_path=Path(tempfile.mkdtemp()) / "active_gcs.json")
    fleetM.activate_thread(222222)
    rM = OnlineRunner(engM, fakeM, thread_id=111111, poll_seconds=3,
                      role="main", fleet=fleetM,
                      bot_label="Bot 1 (@virfasmihorfadim1, main)")
    fleetM.register_main(rM, "virfasmihorfadim1")
    fakeM.inboxes = {111111: [], 222222: []}
    rM.poll_once(111111)  # baselines
    rM.poll_once(222222)
    # Slider ON in GC A only: a message in GC B must NOT be noted/slid.
    fakeM.inboxes[111111].append(_FakeMsg("7001", 1, "!sliderply AAA"))
    rM.poll_once(111111)
    fakeM.inboxes[222222].append(_FakeMsg("7002", 2, "hello B"))
    rM.poll_once(222222)
    check("multi-GC: slider state is isolated per GC",
          engM.gc_state(111111).slider_text == "AAA"
          and engM.gc_state(222222).slider_text is None
          and engM.gc_state(222222).chain_item_id is None)
    # Slide lock in GC A only: friend1's message in B gets no slide,
    # the same message in A does.
    fakeM.inboxes[111111].append(_FakeMsg("7003", 1, "!slideon @friend1 LOCKED"))
    rM.poll_once(111111)
    fakeM.sent.clear()
    fakeM.inboxes[222222].append(_FakeMsg("7004", 2, "speaking in B"))
    rM.poll_once(222222)
    in_b = [t for t, ids in fakeM.sent if ids == [222222]]
    fakeM.inboxes[111111].append(_FakeMsg("7005", 2, "speaking in A"))
    rM.poll_once(111111)
    in_a = [t for t, ids in fakeM.sent if ids == [111111]]
    check("multi-GC: slide lock fires in its own GC only",
          "LOCKED" not in in_b and "LOCKED" in in_a)
    # !stop in GC B must not stop GC A's dsay state (engine-level).
    engM.handle("irwnks", "!dsay spamA")  # default GC = seed (111111)
    engM.process_message({"sender": "irwnks", "text": "!stop",
                          "thread_id": 222222})
    check("multi-GC: !stop in GC B leaves GC A's dsay running",
          engM.gc_state(111111).dsay_run_id != 0)
    engM.process_message({"sender": "irwnks", "text": "!stop",
                          "thread_id": 111111})
    # Inbox watcher: !active from the owner in an unknown GC activates
    # it fleet-wide and posts the confirmation there.
    fakeM.fake_inbox_threads = [SimpleNamespace(
        thread_id=333333, title="Fresh GC", last_text="!active",
        last_sender=1, users={1: "irwnks", 2: "friend1"})]
    rM._watcher_tick()
    check("multi-GC: watcher activates a new GC on owner !active",
          333333 in fleetM.active_thread_ids()
          and any(t == "✅ Bot activated in this GC" and ids == [333333]
                  for t, ids in fakeM.sent))
    # ...but a member's !active does nothing.
    fakeM.fake_inbox_threads = [SimpleNamespace(
        thread_id=444444, title="Nope", last_text="!active",
        last_sender=2, users={1: "irwnks", 2: "friend1"})]
    rM._watcher_tick()
    check("multi-GC: watcher ignores !active from non-admins",
          444444 not in fleetM.active_thread_ids())
    # !gcs lists the active set; !deactive removes just that GC.
    out = rM._gc_command("irwnks", "!gcs", 111111)
    check("multi-GC: !gcs lists active GCs",
          out is True and any("Active GCs" in t and "222222" in t
                              for t, _ in fakeM.sent))
    rM._gc_command("irwnks", "!deactive", 222222)
    check("multi-GC: !deactive removes only that GC",
          222222 not in fleetM.active_thread_ids()
          and 111111 in fleetM.active_thread_ids())
    # Persistence: a fresh fleet on the same file sees the same set.
    fleetM2 = BotFleet(engM, thread_id=999999, poll_seconds=3,
                       active_path=fleetM._active_path)
    check("multi-GC: active GCs persist across restarts",
          111111 in fleetM2.active_thread_ids()
          and 333333 in fleetM2.active_thread_ids()
          and 222222 not in fleetM2.active_thread_ids())

    print(f"\n{'ALL ONLINE TESTS PASSED' if not failures else str(len(failures)) + ' TEST(S) FAILED'}")
    return 0 if not failures else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=f"RNK GC Userbot ONLINE runner (bot @{BOT_USERNAME})")
    parser.add_argument("--thread", help="GC thread id or full /direct/t/<id>/ link")
    parser.add_argument("--session-file",
                        help="private local file containing ONLY the sessionid")
    parser.add_argument("--poll", type=float, default=DEFAULT_POLL_SECONDS,
                        help=f"poll seconds (min {MIN_POLL_SECONDS})")
    parser.add_argument("--check", action="store_true",
                        help="log in, verify the account + thread, then exit")
    parser.add_argument("--self-test", action="store_true",
                        help="offline fake-client tests, no login, no network")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    # SESSION SECTION: if RP pasted sessionids into the file, they win
    # over prompts (explicit --session-file / IG_SESSIONID still win
    # over the section). The first entry logs in Bot 1; the rest are
    # auto-added as Bot 2, 3, 4... after startup.
    file_sessions = configured_sessions()
    use_file = bool(file_sessions) and not args.session_file \
        and not os.environ.get("IG_SESSIONID")
    if use_file:
        os.environ["IG_SESSIONID"] = file_sessions[0]
        print(f"[ꪹ-᭢-ƙ 🐉 ::  SESSION] using the SESSION SECTION in this file "
              f"({len(file_sessions)} session(s) pasted) - no prompts.")
    if not args.thread and GC_THREAD.strip():
        args.thread = GC_THREAD.strip()
        print("[ꪹ-᭢-ƙ 🐉 ::  SESSION] GC thread taken from the SESSION SECTION too.")
    if not args.thread:
        # THE ACTUAL RUN PATH: running this file directly (no arguments,
        # e.g. VS Code's Run button) starts INTERACTIVE LIVE mode - it
        # asks for the GC thread and the sessionid (hidden prompt, your
        # machine only), verifies both, then goes live. This file is not
        # a demo: --self-test / the engine file are the offline parts.
        try:
            print("=" * 60)
            print("  RNK GC USERBOT - LIVE (bot @virfasmihorfadim1, owner @irwnks)")
            print("=" * 60)
            args.thread = input(
                "\nPaste your GC thread link (or just the thread number):\n> ").strip()
            if not args.thread:
                print("No thread given - exiting.")
                return 1
            if not args.session_file and not os.environ.get("IG_SESSIONID"):
                sid = getpass.getpass(
                    "Paste the @virfasmihorfadim1 sessionid (hidden, nothing will show):\n> ").strip()
                if not sid:
                    print("No sessionid given - exiting.")
                    return 1
                os.environ["IG_SESSIONID"] = sid  # this process only, never saved
            interactive = True
        except EOFError:
            parser.print_usage()
            print("\nNon-interactive run: pass --thread <id or GC link> and set "
                  "IG_SESSIONID locally. Never paste a sessionid in chat.")
            return 2
    else:
        interactive = False

    thread_id = extract_thread_id(args.thread)
    sessionid = read_sessionid(args.session_file)
    client, _me = build_client(sessionid, expected_username=BOT_USERNAME)

    engine = UserbotEngine()  # admins.json / welcome.json next to THIS file
    fleet = BotFleet(engine, thread_id, args.poll)
    runner = OnlineRunner(engine, client, thread_id, poll_seconds=args.poll,
                          role="main", fleet=fleet,
                          bot_label=f"Bot 1 (@{BOT_USERNAME}, main)")
    fleet.register_main(runner, BOT_USERNAME)

    if args.check or interactive:
        thread = client.direct_thread(thread_id, amount=1)
        runner.refresh_usernames(thread)
        names = ", ".join(f"@{u}" for u in sorted(runner.username_by_pk.values()))
        print(f"[ꪹ-᭢-ƙ 🐉 ::  CHECK] thread {thread_id} reachable ✅ members seen: {names or '(none in first page)'}")
        if args.check:
            print("[ꪹ-᭢-ƙ 🐉 ::  CHECK] session + thread OK. Run without --check to go live.")
            return 0
        answer = input("\nCheck passed ✅  Start the bot LIVE in that GC now? [y/N] ").strip().lower()
        if answer != "y":
            print("Not started.")
            return 0

    if use_file and len(file_sessions) > 1:
        # Extra bots from the SESSION SECTION - no prompts at all.
        for extra in file_sessions[1:]:
            print(fleet.add_bot_by_session(extra))

    if interactive and not use_file:
        # Optional extra bots, added the SAFE way: hidden prompts in this
        # terminal, nothing posted in the GC. (In-GC adding also works
        # later via !addbot, but that sessionid is visible to members.)
        while True:
            extra = getpass.getpass(
                "\nAdd another bot? Paste its sessionid (hidden), or press "
                "Enter to start: ").strip()
            if not extra:
                break
            print(fleet.add_bot_by_session(extra))

    try:
        runner.run_forever()
    except KeyboardInterrupt:
        print("\n[ꪹ-᭢-ƙ 🐉] stopped by user. Bye!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
