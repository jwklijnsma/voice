# Phone app and phone calls

Voice runs as an app on your **iPhone** or **Android** phone (a web app you add to
your home screen; no app store needed). Use it for a conversation in the room, or to
**translate a phone call** with a second phone on speaker.

![Voice on a phone during a call](../assets/screenshot-phone.png){ width="320" }

## How a call works

Phones don't let apps listen in on a normal call, so Voice listens over the speaker:

```mermaid
flowchart LR
    caller["📞 Caller<br/>(speaks Dutch)"] <--> callphone["Your phone<br/>on speaker"]
    callphone -- "Dutch from the speaker" --> voice["📱 Voice<br/>(second phone, iPad or Mac)"]
    you["🧑 You<br/>(speak Farsi)"] -- "Farsi" --> voice
    voice -- "Farsi on screen" --> you
    voice -- "Dutch spoken aloud" --> callphone
```

1. Put the call **on speaker** and lay the Voice device next to it.
2. The caller speaks Dutch: the Farsi translation appears on the Voice screen.
3. You answer in Farsi: Voice says the Dutch translation out loud and the caller hears
   it through your phone.

Voice hears by itself whether a sentence is Dutch or Farsi. While it speaks, it does not
listen, so it never translates its own voice. Because of that, take turns: wait until
Voice has finished speaking.

!!! tip "Tips for calls"
    - Tell the caller first: *"Ik gebruik een vertaalapp, na elke zin even wachten."*
      (I'm using a translation app, please pause after each sentence.)
    - Turn the volume of both phones up; keep them about 20 cm apart.
    - In ⚙ set the pause to **1 s**: speech through a phone speaker has more gaps.
    - The **🔊 NL** button (on by default) speaks the Dutch translations; **🔊 FA** also
      speaks the Farsi ones.

The device that is on the call cannot run Voice at the same time: the call takes the
microphone. Use a second phone, a tablet or the Mac.

## 1. Let phones reach Voice over https

Phones only allow the microphone on `https://`. Start the server with `--https`:

=== "Mac app"

    Install (or reinstall) with `--phones`:

    ```bash
    curl -fsSL https://raw.githubusercontent.com/jwklijnsma/voice/main/scripts/install-macos.sh \
      | bash -s -- --ollama http://192.168.1.20:11434 --phones
    ```

    or add `--https` to `VOICE_SERVE_ARGS` in `~/.voice/env` and restart Voice.

=== "Server"

    ```bash
    voice serve --https
    ```

=== "Docker"

    ```bash
    docker run -d -p 8765:8765 -v voice-tls:/root/.voice/tls \
      -e VOICE_OLLAMA_URL=http://192.168.1.20:11434 voice voice serve --host 0.0.0.0 --https
    ```

At start it prints the addresses for your phone:

```text
voice 0.2.0: https://localhost:8765/  (Ollama http://192.168.1.20:11434, model gemma4:12b)
  on your phone: https://192.168.1.30:8765/   (first install the certificate: https://192.168.1.30:8765/ca.crt)
```

`--https` creates a small private certificate authority in `~/.voice/tls` (once) and a
certificate for this machine's names and addresses. Extra names: `--tls-host voice.lan`.

!!! note "Already have a reverse proxy with a real certificate?"
    Then put Voice behind it (with WebSocket support for `/ws`) and skip step 2.

## 2. Trust the certificate on the phone (once)

=== "iPhone / iPad"

    1. Open `https://<address>:8765/ca.crt` in **Safari** and tap **Allow** to download
       the profile.
    2. **Settings › General › VPN & Device Management** › *Voice local CA* › **Install**.
    3. **Settings › General › About › Certificate Trust Settings** › turn on
       **Voice local CA**.

=== "Android"

    1. Open `https://<address>:8765/ca.crt` in **Chrome**; it is downloaded.
    2. **Settings › Security & privacy › More security settings › Encryption &
       credentials › Install a certificate › CA certificate** and pick `voice-ca.crt`.
       (The menu names differ a little per brand; search Settings for *certificate*.)

The first time, the browser warns about the certificate because it is not trusted yet;
that is expected. After step 2 the warning is gone.

## 3. Install the app

=== "iPhone / iPad"

    Open `https://<address>:8765/` in Safari › **Share** › **Add to Home Screen**.

=== "Android"

    Open `https://<address>:8765/` in Chrome › **⋮** › **Install app**
    (or ⚙ › **Install as app** in Voice).

Open **Voice** from the home screen, press **Start** and allow the microphone. The
screen stays on while Voice listens.

## Voices

| Language | Server (Piper) | Phone's own voice |
|---|---|---|
| Dutch | `nl_NL-mls-medium` (installed by the Mac installer and the Docker image) | iPhone and Android have Dutch voices |
| Farsi | `fa_IR-gyro-medium` | most phones have none - use the Piper voice |

Voice uses the server voice when there is one, otherwise the phone's. ⚙ shows which is
used. Better Dutch on an iPhone: **Settings › Accessibility › Spoken Content › Voices ›
Dutch**, download an *Enhanced* voice.

If the spoken translation sounds quiet on an iPhone, turn the volume up while it
speaks, or use an iPad, an Android phone or the Mac as the Voice device.
