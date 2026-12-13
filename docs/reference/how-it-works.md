# How it works

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Voice server
    participant W as Whisper
    participant O as Ollama
    B->>S: 16 kHz PCM, every 100 ms (WebSocket)
    S->>W: utterance so far (every 0.7 s while speaking)
    W-->>S: partial text
    S-->>B: partial
    Note over S: pause detected - sentence done
    S->>W: whole sentence: Dutch or Farsi? then transcribe (beam search)
    W-->>S: text + language
    S-->>B: final
    S->>O: /api/chat to the other language, with the last 3 sentence pairs
    O-->>S: translation tokens
    S-->>B: tr_delta … tr_done
    S-->>B: tts (when speaking is on)
```

## In the browser

An `AudioWorklet` takes the microphone (with the browser's echo cancellation,
noise suppression and gain control on), mixes it to mono, resamples it to 16 kHz
and sends 16-bit PCM over the WebSocket every 100 ms.

## Sentence detection

The server cuts the stream into utterances with a small energy detector: the
first half second measures the room, after that anything clearly louder than the
background is speech. An utterance ends after a pause (`VOICE_SILENCE_MS`); one
that goes on too long (`VOICE_MAX_SEGMENT_S`) is cut at its quietest moment in the
last two seconds. 300 ms of audio before the speech started is kept, so the first
syllable is not lost. Clicks shorter than 250 ms are ignored.

Whisper recognises whole sentences far better than fixed chunks, which is why
Voice waits for the pause for the final text and only shows quick partial guesses
while you speak.

## Dutch or Farsi?

For every finished sentence Whisper's language detection runs first, but only Dutch
and Farsi can win: Whisper often hears Farsi as Arabic or Urdu, and a short Dutch
sentence as German or Afrikaans, so those count (at half weight) towards Farsi and
Dutch. The sentence is then transcribed in that language and translated into the
other one. Partial guesses skip detection and use the language of the last sentence.

## Speaking without hearing itself

When the phone speaks a translation it tells the server (`drop`) to forget anything
the microphone picked up, and ignores the microphone until 0.4 s after it finished
speaking. That keeps Voice from translating its own voice - and means one person
talks at a time.

## Three stages, three queues

Recognition and translation run as separate tasks, so sentence 2 is being
recognised while sentence 1 is still being translated. Partial transcripts only
run when Whisper is idle, so they never delay a final sentence.

## Translation

Each sentence goes to Ollama's `/api/chat` with a system prompt for the target
language and style, the last three sentence pairs (in the same direction) as earlier
turns (so pronouns, names and register stay consistent), and `think: false`. The answer is streamed to the
browser token by token. `translategemma` models get the fixed prompt they were
trained on instead.

## Whisper clean-up

Text is dropped when Whisper is unsure there was speech (`no_speech_prob` high and
`avg_logprob` low), and well-known hallucinations such as *"Ondertiteling door de
Amara.org gemeenschap"* are filtered. The last two Dutch sentences are given to
Whisper as a prompt, which helps with names.
