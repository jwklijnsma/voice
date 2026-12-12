# How it works

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Voice server
    participant W as Whisper
    participant O as Ollama
    B->>S: 16 kHz PCM, every 100 ms (WebSocket)
    S->>W: utterance so far (every 0.7 s while speaking)
    W-->>S: partial Dutch
    S-->>B: partial
    Note over S: pause detected - sentence done
    S->>W: whole sentence (beam search)
    W-->>S: Dutch
    S-->>B: final
    S->>O: /api/chat, stream, with the last 3 sentence pairs
    O-->>S: Farsi tokens
    S-->>B: fa_delta … fa_done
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

## Three stages, three queues

Recognition and translation run as separate tasks, so sentence 2 is being
recognised while sentence 1 is still being translated. Partial transcripts only
run when Whisper is idle, so they never delay a final sentence.

## Translation

Each sentence goes to Ollama's `/api/chat` with a system prompt for the chosen
style, the last three Dutch/Farsi pairs as earlier turns (so pronouns, names and
register stay consistent), and `think: false`. The answer is streamed to the
browser token by token. `translategemma` models get the fixed prompt they were
trained on instead.

## Whisper clean-up

Text is dropped when Whisper is unsure there was speech (`no_speech_prob` high and
`avg_logprob` low), and well-known hallucinations such as *"Ondertiteling door de
Amara.org gemeenschap"* are filtered. The last two Dutch sentences are given to
Whisper as a prompt, which helps with names.
