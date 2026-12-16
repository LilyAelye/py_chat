
import time
import re
import pytchat
import yt_dlp


def normalize_channel(channel):
    """Normalize a YouTube @handle or channel URL."""

    channel = channel.strip()

    if channel.startswith("http"):
        return channel.rstrip("/") + "/live"

    channel = channel.lstrip("@")

    return f"https://www.youtube.com/@{channel}/live"


def find_active_stream(channel):
    """Find the currently active livestream of a channel."""

    url = normalize_channel(channel)

    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "extract_flat": False,
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:

            info = ydl.extract_info(
                url,
                download=False
            )

            if not info:
                return None

            # Handle playlist-style results if returned.
            entries = info.get("entries")

            if entries:
                candidates = entries
            else:
                candidates = [info]

            for video in candidates:

                if not video:
                    continue

                video_id = video.get("id")

                is_live = (
                    video.get("is_live") is True
                    or video.get("live_status") == "is_live"
                )

                if video_id and is_live:
                    return video_id

    except Exception as e:
        print(f"[YouTube] Stream discovery error: {e}")

    return None


def listen_youtube(channel_name, on_message):
    """
    Automatically finds and listens to a channel's active
    YouTube livestream.

    No API key required.
    """

    print(
        f"[YouTube] Searching for live stream: {channel_name}"
    )

    seen_messages = set()

    while True:

        chat = None

        try:

            video_id = find_active_stream(
                channel_name
            )

            if not video_id:

                print(
                    f"[YouTube] {channel_name} is not live. "
                    "Retrying in 30 seconds..."
                )

                time.sleep(30)
                continue

            print(
                f"[YouTube] Found active stream: {video_id}"
            )

            chat = pytchat.create(
                video_id=video_id
            )

            print(
                f"[YouTube] Connected to live chat!"
            )

            while chat.is_alive():

                chat_data = chat.get()

                for c in chat_data.sync_items():

                    message_id = c.id

                    # Prevent duplicate messages after reconnecting.
                    if message_id in seen_messages:
                        continue

                    seen_messages.add(message_id)

                    # Keep memory usage bounded.
                    if len(seen_messages) > 5000:
                        seen_messages.clear()

                    author = c.author.name

                    message = c.message

                    icon = c.author.imageUrl

                    msg_data = {
                        "id": f"yt_{message_id}",

                        "platform": "youtube",

                        "author": author,

                        "message": message,

                        "icon": icon,

                        "emotes": [],
                    }

                    print(
                        f"{author} : {message} {icon}"
                    )

                    on_message(msg_data)

                time.sleep(0.1)

            print(
                "[YouTube] Stream ended or chat disconnected."
            )

        except KeyboardInterrupt:

            print("[YouTube] Listener stopped.")
            break

        except Exception as e:

            print(
                f"[YouTube] Stream error: {e}"
            )

        finally:

            if chat and hasattr(chat, "terminate"):
                chat.terminate()

        print(
            "[YouTube] Searching for the next active stream..."
        )

        time.sleep(10)
