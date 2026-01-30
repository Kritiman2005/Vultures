import whisper

model = whisper.load_model("base", device="cuda")

def transcribe_audio(audio_path: str) -> str:
    result = model.transcribe(
        audio_path,
        language="hi",
        fp16=True
    )
    return result["text"]