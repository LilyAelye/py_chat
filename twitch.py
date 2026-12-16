import json
import re
import socket
import time
import urllib.request

# In-memory avatar cache to prevent duplicate network calls

avatar_cache = {}

def get_twitch_avatar(username):
    """Fetches profile avatar URL via Twitch GQL with fallback to DecAPI."""

    
    username = username.lower().strip()

    if username in avatar_cache:
        return avatar_cache[username]

    # Attempt 1: Fetch directly via Twitch GraphQL
    url = "https://gql.twitch.tv/gql"

    headers = {
        "Client-ID": "kimne78kx3ncx6brogo4mv6wki5h1ko",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36"
        ),
        "Content-Type": "application/json",
    }

    payload = json.dumps({
        "query": (
            f'query {{ user(login: "{username}") '
            "{ profileImageURL(width: 70) } }"
        )
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            url,
            data=payload,
            headers=headers
        )

        with urllib.request.urlopen(req, timeout=3) as response:
            res_data = json.loads(
                response.read().decode("utf-8")
            )

            avatar_url = (
                res_data
                .get("data", {})
                .get("user", {})
                .get("profileImageURL")
            )

            if avatar_url:
                avatar_cache[username] = avatar_url
                return avatar_url

    except Exception:
        pass


    # Attempt 2: DecAPI fallback
    try:
        fallback_url = (
            f"https://decapi.me/twitch/avatar/{username}"
        )

        req = urllib.request.Request(
            fallback_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36"
                )
            },
        )

        with urllib.request.urlopen(req, timeout=3) as response:
            avatar_url = (
                response.read()
                .decode("utf-8")
                .strip()
            )

            if avatar_url and avatar_url.startswith("http"):
                avatar_cache[username] = avatar_url
                return avatar_url

    except Exception:
        pass


    # Attempt 3: Twitch default avatar
    default_icon = (
        "https://static-cdn.jtvnw.net/"
        "user-default-pictures-uv/"
        "75305db0-262e-4341-b07a-140d952ae248/"
        "profile_image-70x70.png"
    )
    print("Failed to retrieve from all sources")

    avatar_cache[username] = default_icon

    return default_icon
    

def parse_irc_tags(tag_string):
    """
        Parse Twitch IRC tags.

        ```
        Example:

            badge-info=;badges=...;emotes=25:0-4/1902:6-10;...

        becomes:

            {
                "badge-info": "",
                "badges": "...",
                "emotes": "25:0-4/1902:6-10",
                ...
            }
    """

    tags = {}

    if not tag_string:
        return tags

    for item in tag_string.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            tags[key] = value
        else:
            tags[item] = ""

    return tags


def parse_twitch_emotes(emote_tag, message):
    """
    Convert Twitch's emotes IRC tag into structured emote data.

    ```
    Twitch sends positions like:

        emotes=25:0-4/1902:6-10

    where:

        25     = Twitch emote ID
        0-4    = character positions in the message

    Returns a list of dictionaries.
    """

    if not emote_tag:
        return []

    emotes = []

    for emote_group in emote_tag.split("/"):
        if not emote_group:
            continue

        try:
            emote_id, positions = emote_group.split(":", 1)
        except ValueError:
            continue

        for position in positions.split(","):
            try:
                start, end = position.split("-", 1)

                start = int(start)
                end = int(end)

            except (ValueError, TypeError):
                continue

            # Twitch's positions are UTF-16 based in some IRC contexts.
            # For ordinary ASCII/emote-code messages, these map directly.
            emotes.append({
                "id": emote_id,
                "start": start,
                "end": end,
            })

    return emotes


def listen_twitch(channel_name, on_message):
    """Connect to Twitch IRC anonymously and listen for chat messages."""

    
    server = "irc.chat.twitch.tv"
    port = 6667

    nickname = "justinfan88888"

    channel_name = (
        channel_name
        .lower()
        .replace("@", "")
        .strip()
    )

    channel = f"#{channel_name}"

    print(f"[Twitch] Connecting to channel {channel}...")

    sock = socket.socket()

    try:
        sock.connect((server, port))

        # Request Twitch IRC tags.
        #
        # This is IMPORTANT because emote information is
        # contained inside the IRC tags.
        sock.send(
            b"CAP REQ :twitch.tv/tags twitch.tv/commands\r\n"
        )

        sock.send(
            b"PASS SCHMOOPIIE\r\n"
        )

        sock.send(
            f"NICK {nickname}\r\n".encode("utf-8")
        )

        sock.send(
            f"JOIN {channel}\r\n".encode("utf-8")
        )

        print(
            f"[Twitch] Connected to chat channel: {channel}"
        )

    except Exception as e:
        print(
            f"[Twitch] Connection failed: {e}"
        )
        return


    buffer = ""

    while True:

        try:
            data = sock.recv(4096)

            if not data:
                print("[Twitch] Connection closed.")
                break

            buffer += data.decode(
                "utf-8",
                errors="ignore"
            )

            lines = buffer.split("\r\n")

            buffer = lines.pop()

            for line in lines:

                if not line:
                    continue


                # Twitch keepalive
                if line.startswith("PING"):
                    sock.send(
                        b"PONG :tmi.twitch.tv\r\n"
                    )
                    continue


                # We only care about PRIVMSG.
                if " PRIVMSG " not in line:
                    continue


                #
                # Twitch IRC format:
                #
                # @tags :username!username@username.tmi.twitch.tv
                # PRIVMSG #channel :message
                #

                tags = {}

                if line.startswith("@"):

                    try:
                        tag_part, line = line.split(
                            " ",
                            1
                        )

                        tags = parse_irc_tags(
                            tag_part[1:]
                        )

                    except ValueError:
                        continue


                # Extract author
                author_match = re.search(
                    r":([^!]+)!",
                    line
                )

                if not author_match:
                    continue

                author = author_match.group(1)


                # Extract message
                message_match = re.search(
                    r" PRIVMSG #[^\s]+ :(.+)$",
                    line
                )

                if not message_match:
                    continue

                message = message_match.group(1)


                # Parse Twitch emotes
                emotes = parse_twitch_emotes(
                    tags.get("emotes", ""),
                    message
                )

                icn=get_twitch_avatar(author)
                msg_data = {
                    "id": (
                        f"tw_{time.time()}_"
                        f"{author}_"
                        f"{hash(message)}"
                    ),

                    "platform": "twitch",

                    "author": author,

                    "message": message,

                    "icon": icn,

                    # Twitch emote metadata
                    "emotes": emotes,
                }


                # Send everything to main.py
                print(f"{author} : ",message, icn)
                on_message(msg_data)


        except Exception as e:

            print(
                f"[Twitch] Stream error: {e}"
            )

            time.sleep(2)
