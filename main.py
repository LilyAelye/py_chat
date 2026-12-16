import json
import os
import threading
import time

from twitch import listen_twitch
from youtube import listen_youtube

CHAT_FILE = "chat.json"
MAX_MESSAGES = 50

messages = []
messages_lock = threading.Lock()

def load_messages():
    """Load existing messages from chat.json."""
    global messages


    if not os.path.exists(CHAT_FILE):
        messages = []
        return

    try:
        with open(CHAT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, list):
            messages = data[-MAX_MESSAGES:]
        else:
            messages = []

    except (json.JSONDecodeError, OSError):
        messages = []


def save_messages():
    """Write the current message list to chat.json."""
    temp_file = CHAT_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(
            messages[-MAX_MESSAGES:],
            f,
            ensure_ascii=False,
            indent=2
        )

    # Replace the old file atomically.
    os.replace(temp_file, CHAT_FILE)


def on_message(message):
    """
    Called by Twitch whenever a new chat message arrives.


    `message` is the dictionary created by twitch.py.
    """

    global messages

    with messages_lock:
        messages.append(message)

        # Keep the file from growing forever.
        if len(messages) > MAX_MESSAGES:
            messages = messages[-MAX_MESSAGES:]

        try:
            save_messages()
        except OSError as e:
            print(f"[Main] Failed to save chat.json: {e}")

def twitch_worker(channel):
    """Run the Twitch listener in its own thread."""
    try:
     listen_twitch(channel, on_message)
    except Exception as e:
      print(f"[Twitch] Listener crashed: {e}")
def youtube_worker(channel):
    """Run the Youtube listener in its own thread."""
    try:
     listen_youtube(channel, on_message)
    except Exception as e:
      print(f"[Youtube] Listener crashed: {e}")

def main():
    channel = input("Twitch channel (optional): ").strip().lstrip("@")
    channelYT = input("Youtube channel (optional): ").strip().lstrip("@")

    if not channel and not channelYT:
        print("No channel specified.")
        return

    load_messages()

    # Make sure chat.json exists even before the first message.
    with messages_lock:
        try:
            save_messages()
        except OSError as e:
            print(f"[Main] Could not create chat.json: {e}")
            return

    print()
    print(f"[Main] Starting chat bridge for #{channel}")
    print(f"[Main] Writing messages to {CHAT_FILE}")
    print("[Main] Press Ctrl+C to stop.")
    print()
    if channel:
        thread = threading.Thread(
            target=twitch_worker,
            args=(channel,),
            daemon=True
        )

        thread.start()
    if channelYT:
        thread2 = threading.Thread(
            target=youtube_worker,
            args=(channelYT,),
            daemon=True
        )
        thread2.start()

    try:
        if thread:
            while thread.is_alive():
                time.sleep(1)
        else:
            if channelYT:
                while thread2.is_alive():
                    time.sleep(1)
    except KeyboardInterrupt:
        print("\n[Main] Stopping...")


if __name__ == "__main__":
    main()
