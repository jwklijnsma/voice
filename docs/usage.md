# Using it

![Voice](assets/screenshot-dark.png)

1. Press **Start** (or the space bar) and speak Dutch.
2. While you talk, the Dutch text appears in grey on the left.
3. When you pause (0.65 s by default), the sentence is final and the Farsi
   translation streams in on the right.
4. Press **Stop** (or space) when you're done; the last sentence is translated
   straight away.

The level bar next to the button turns orange while Voice hears speech.

## Large view

Press **⤢** or ++f++ to show the Farsi in large type, with the Dutch small above it
and older sentences dimmed - handy to turn the laptop towards the person you are
talking to.

![Large view](assets/screenshot-large.png)

## Type instead of speak

Type Dutch in the box at the bottom and press ++enter++. It is translated the same
way, with the same context.

## Speak the Farsi aloud

Turn on **Speak the Farsi translation** in ⚙. Voice uses the Piper voice on the
server when one is set (`VOICE_TTS_VOICE`), otherwise a Farsi voice of your
operating system if it has one. Each sentence also gets a *speak* link.

## Settings in the app (⚙)

| Setting | |
|---|---|
| Translation model | any model on your Ollama servers |
| Farsi style | *Spoken* (محاوره‌ای, how people talk) or *Formal* (کتابی, written Persian) |
| Sentence ends after a pause of | 0.4 s (fastest, may split sentences), 0.65 s, 1 s (slow speakers) |
| Show Dutch while speaking | live partial transcript on or off |
| Microphone | which input to use |

These are saved in the browser.

## Keep the conversation

**⧉** copies the whole conversation (time, Dutch, Farsi), **⭳** downloads it as a
text file and **✕** clears it - which also clears the translation context.

## Keyboard

| Key | |
|---|---|
| ++space++ | start / stop the microphone |
| ++f++ | large view on / off |
| ++enter++ | translate the typed text |
