import fasttext

model = fasttext.load_model('lid.176.bin') 


def detect_language(text: str) -> str:
    try: 
        if len(text.strip()) < 10:
            return "unknown"

        predictions = model.predict(text.replace('\n', ' '))
        lang_code = predictions[0][0].replace('__label__','')
        return lang_code
    except Exception as e:
        print(f"Language detection error: {e}")
        return "unknown"    
        
