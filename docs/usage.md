# Using it

![Voice](assets/screenshot-dark.png)

1. Press **Start** (or the space bar) and speak Dutch or Farsi.
2. While someone talks, their words appear in grey.
3. When they pause (0.65 s by default), the sentence is final and the translation
   streams in below it, in large type.
4. Press **Stop** (or space) when you're done; the last sentence is translated
   straight away.

The conversation reads like a chat: what was said in **Dutch** is on the left (blue),
what was said in **Farsi** on the right (orange); each bubble shows the original
small and the translation large. The bar under the button shows the sound level.

For phone calls, see [Phone app and calls](getting-started/phone.md).

## Large view

Press **⤢** or ++f++ to show all Farsi in large type and the Dutch small, with older
sentences dimmed - handy for the person who reads Farsi.

![Large view](assets/screenshot-large.png)

## Type instead of speak

Type Dutch or Farsi in the box at the bottom and press ++enter++. Voice sees from the
script which language it is and translates it the same way, with the same context.

## Speak translations aloud

**🔊 NL** speaks the Dutch translations (on by default - for the Dutch speaker or a
caller), **🔊 FA** the Farsi ones. Voice uses a Piper voice on the server when one is
set (`VOICE_TTS_VOICE_NL`, `VOICE_TTS_VOICE`), otherwise the device's own voice for
that language. While Voice speaks it does not listen. Each sentence also gets a
*speak* link.

## Settings in the app (⚙)

| Setting | |
|---|---|
| Who speaks | *Dutch + Farsi* (detect each sentence), *only Dutch* or *only Farsi* |
| Translation model | any model on your Ollama servers |
| Style | *Spoken* (محاوره‌ای, je/jij) or *Formal* (کتابی, u) |
| Sentence ends after a pause of | 0.4 s (fastest, may split sentences), 0.65 s, 1 s (slow speakers) |
| Show text while someone speaks | live partial transcript on or off |
| Microphone | which input to use |

These are saved in the browser.

## Keep the conversation

Under **⋯**: copy the whole conversation, download it as a text file, or clear it -
which also clears the translation context.

## Keyboard

| Key | |
|---|---|
| ++space++ | start / stop the microphone |
| ++f++ | large view on / off |
| ++enter++ | translate the typed text |
