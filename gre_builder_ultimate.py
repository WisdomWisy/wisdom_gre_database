import os
import json
import asyncio
import logging
from typing import List, Literal

import aiofiles
import aiohttp
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from rich.logging import RichHandler
from rich.console import Console
from openai import AsyncOpenAI
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

# ----------------- Configuration & Setup -----------------
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

if not OPENAI_API_KEY or not ELEVENLABS_API_KEY:
    raise ValueError("Missing OPENAI_API_KEY or ELEVENLABS_API_KEY in environment variables.")

# Setup Rich Logging
FORMAT = "%(message)s"
logging.basicConfig(
    level="INFO", format=FORMAT, datefmt="[%X]", handlers=[RichHandler(rich_tracebacks=True, markup=True)]
)
logger = logging.getLogger("rich")
console = Console()

# Instantiate OpenAI client
client = AsyncOpenAI(api_key=OPENAI_API_KEY)

# Constants
DATABASE_FILE = "gre_database_premium.json"
AUDIO_DIR = "audio"
INPUT_FILE = "initial_words_list.txt"
ELEVENLABS_VOICE_ID = "EXAVITQu4vr4xnSDxMaL"  # Rachel Voice by default
CONCURRENCY_LIMIT = 5  # Adjust based on API rate limits

# Global flag to signal graceful shutdown on fatal errors (like out of credits)
SHUTDOWN_FLAG = False

# ----------------- Pydantic Models -----------------
class Translations(BaseModel):
    fr: str = Field(description="Traduction principale en français")
    es: str = Field(description="Traduction principale en espagnol")

class Mnemonics(BaseModel):
    en: str = Field(description="Astuce mnémotechnique intelligente en anglais")
    fr: str = Field(description="Astuce mnémotechnique intelligente en français")
    es: str = Field(description="Astuce mnémotechnique intelligente en espagnol")

class Etymology(BaseModel):
    en: str = Field(description="Racine latine/grecque expliquée en anglais")
    fr: str = Field(description="Racine expliquée en français")
    es: str = Field(description="Racine expliquée en espagnol")

class WordDetails(BaseModel):
    original_input: str = Field(description="Le mot exact, potentiellement mal orthographié, reçu en entrée")
    word: str = Field(description="L'orthographe stricte et correcte du mot en anglais")
    phonetic: str = Field(description="La transcription phonétique en alphabet phonétique international (API)")
    difficulty: Literal["medium", "hard"] = Field(description="Le niveau de difficulté du mot selon les standards du GRE")
    part_of_speech: str = Field(description="La nature grammaticale du mot (ex: verb, noun, adjective)")
    definition_en: str = Field(description="Définition académique et concise en anglais")
    translations: Translations
    synonyms: List[str] = Field(description="3 à 5 synonymes en anglais")
    antonyms: List[str] = Field(description="2 à 3 antonymes en anglais")
    gre_context_sentences: List[str] = Field(description="2 phrases d'exemples académiques (style GRE)")
    mnemonics: Mnemonics
    etymology: Etymology


# ----------------- Helper Functions -----------------
async def load_database(filepath: str) -> dict:
    """Loads the database if it exists, otherwise returns an empty dictionary."""
    if os.path.exists(filepath):
        async with aiofiles.open(filepath, 'r', encoding='utf-8') as f:
            try:
                data = await f.read()
                return json.loads(data)
            except json.JSONDecodeError:
                logger.warning(f"File {filepath} is corrupted or empty. Starting fresh.")
                return {}
    return {}

async def safe_save_database(filepath: str, data: dict):
    """Saves the database to a temporary file first, then replaces the original to prevent corruption."""
    tmp_filepath = f"{filepath}.tmp"
    async with aiofiles.open(tmp_filepath, 'w', encoding='utf-8') as f:
        await f.write(json.dumps(data, indent=4, ensure_ascii=False))
    os.replace(tmp_filepath, filepath)

async def read_words_list(filepath: str) -> List[str]:
    """Reads the input list of words."""
    if not os.path.exists(filepath):
        logger.error(f"Input file {filepath} not found.")
        return []
    async with aiofiles.open(filepath, 'r', encoding='utf-8') as f:
        content = await f.read()
        # Clean lines and remove empty strings
        words = [line.strip().lower() for line in content.splitlines() if line.strip()]
        return words


# ----------------- API Calls -----------------
@retry(
    wait=wait_exponential(multiplier=1, min=2, max=10),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type((Exception,)),
    before_sleep=lambda retry_state: logger.warning(f"Retrying OpenAI API... Attempt {retry_state.attempt_number}")
)
async def generate_word_details(word: str) -> dict:
    """Calls OpenAI API to generate structured data for a given word."""
    prompt = (
        f"Generate comprehensive GRE dictionary details for the English word '{word}'. "
        "Strictly adhere to the provided JSON schema."
    )
    
    system_prompt = (
        "You are a senior lexicographer and GRE vocabulary expert, creating premium content for a language learning application. "
        "You will receive a word that might be misspelled. "
        "CRITICAL RULE: If the input is already a validly spelled English word (even if rare or archaic like 'bate'), DO NOT change it. "
        "ONLY correct obvious typographical errors or non-existent words. "
        "Put the validated or corrected spelling in the 'word' field, and the exact user input in the 'original_input' field. "
        "All definitions, audios, and contexts must be based on the final 'word'."
    )

    completion = await client.beta.chat.completions.parse(
        model="gpt-5-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        response_format=WordDetails,
    )
    
    parsed_data = completion.choices[0].message.parsed
    return parsed_data.model_dump()


@retry(
    wait=wait_exponential(multiplier=1, min=2, max=10),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type((aiohttp.ClientError, asyncio.TimeoutError)),
    before_sleep=lambda retry_state: logger.warning(f"Retrying ElevenLabs API... Attempt {retry_state.attempt_number}")
)
async def generate_audio(word: str) -> bytes:
    """Calls ElevenLabs API to generate TTS audio for the word."""
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"
    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "text": word,
        "model_id": "eleven_monolingual_v1",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
            "speed": 0.85
        }
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, headers=headers) as response:
            if not response.ok:
                error_text = await response.text()
                raise aiohttp.ClientResponseError(
                    response.request_info,
                    response.history,
                    status=response.status,
                    message=f"{response.reason} - {error_text}",
                    headers=response.headers
                )
            audio_data = await response.read()
            return audio_data


# ----------------- Core Worker Pipeline -----------------
async def process_word(word: str, db: dict, semaphore: asyncio.Semaphore):
    """Processes a single word: Generates JSON data, fetches Audio, and updates DB."""
    global SHUTDOWN_FLAG
    async with semaphore:
        if SHUTDOWN_FLAG:
            return False

        # 1. Direct check: is the precise word already a key in DB?
        if word in db:
            existing_entry = db[word]
            audio_path = existing_entry.get("audio_file")
            if audio_path and os.path.exists(audio_path):
                logger.info(f"[green]Skipping '{word}'[/green] - Already exists in database and audio is present.")
                return False  # Indicate it was skipped
                
        # 2. Indirect check: was this misspelled word already corrected and saved?
        for entry in db.values():
            entry_original = entry.get("original_input", "").lower()
            entry_corrected = entry.get("word", "").lower()
            if entry_original == word.lower() or entry_corrected == word.lower():
                audio_path = entry.get("audio_file")
                if audio_path and os.path.exists(audio_path):
                    logger.info(f"[green]Skipping '{word}'[/green] - Already exists in DB (as corrected word '{entry_corrected}') and audio is present.")
                    return False

        logger.info(f"Processing '{word}'...")

        try:
            # 1. Fetch data from OpenAI
            logger.debug(f"Fetching JSON data for '{word}' from GPT-4o...")
            word_details = await generate_word_details(word)
            
            corrected_word = word_details["word"]
            original_input = word_details["original_input"]
            
            if original_input.lower() != corrected_word.lower():
                logger.info(f"[yellow]🛠️ Correction : '{original_input}' a été corrigé en '{corrected_word}'[/yellow]")

            # Check again if corrected_word is already in db (to avoid re-generating audio)
            if corrected_word in db and corrected_word.lower() != word.lower():
                existing_entry = db[corrected_word]
                audio_path = existing_entry.get("audio_file")
                if audio_path and os.path.exists(audio_path):
                    logger.info(f"[green]Skipping '{corrected_word}' (corrected from '{word}')[/green] - Already exists in DB.")
                    return False

            # 2. Fetch Audio from ElevenLabs using CORRECTED word
            logger.debug(f"Fetching audio for '{corrected_word}' from ElevenLabs...")
            audio_bytes = await generate_audio(corrected_word)

            # 3. Save Audio file locally
            audio_filename = f"{corrected_word}.mp3"
            # Replace spaces with underscores for multi-word phrases if any
            clean_filename = audio_filename.replace(" ", "_").lower()
            audio_path = os.path.join(AUDIO_DIR, clean_filename)
            async with aiofiles.open(audio_path, 'wb') as f:
                await f.write(audio_bytes)

            # 4. Integrate audio path into data
            # Use forward slashes for cross-platform compatibility in JSON
            word_details["audio_file"] = f"{AUDIO_DIR}/{clean_filename}"

            # 5. Add to DB dictionary (in-memory) using CORRECTED word as key
            db[corrected_word] = word_details
            
            logger.info(f"[bold green]✅ Successfully processed '{corrected_word}' (input: '{word}')[/bold green]")
            return True # Indicate success

        except Exception as e:
            # Unwrap Tenacity RetryError if any
            original_error = e
            if hasattr(e, 'last_attempt') and e.last_attempt is not None:
                original_error = e.last_attempt.exception()

            error_str = str(original_error).lower()
            if ('insufficient_quota' in error_str or 
                'exceeded your current quota' in error_str or 
                'quota_exceeded' in error_str):
                
                logger.error(f"[bold red]🚨 FATAL ERROR: Crédits épuisés. Arrêt d'urgence lors du mot '{word}' ![/bold red]")
                logger.debug(f"Error details: {original_error}")
                SHUTDOWN_FLAG = True
                return False

            logger.error(f"[bold red]❌ Failed to process '{word}': {original_error}[/bold red]")
            return False


async def main():
    console.rule("[bold blue]🚀 Starting GRE Premium Builder Pipeline")

    # 1. Ensure audio directory exists
    os.makedirs(AUDIO_DIR, exist_ok=True)

    # 2. Load Existing Database
    db = await load_database(DATABASE_FILE)
    logger.info(f"Loaded {len(db)} existing words from database.")

    # 3. Read Input File
    words_to_process = await read_words_list(INPUT_FILE)
    if not words_to_process:
        logger.warning(f"No words found in {INPUT_FILE}. Exiting.")
        return

    logger.info(f"Found {len(words_to_process)} words to process.")

    # 4. Process Words Asynchronously with Concurrency Limit
    semaphore = asyncio.Semaphore(CONCURRENCY_LIMIT)
    
    # We will process in chunks/batches strictly for safe saving purposes, 
    # though asyncio can handle them simultaneously. 
    # Let's batch simply by waiting for multiple tasks, then save.
    batch_size = 10
    
    global SHUTDOWN_FLAG
    total_batches = (len(words_to_process) - 1) // batch_size + 1
    for i in range(0, len(words_to_process), batch_size):
        if SHUTDOWN_FLAG:
            logger.error("[bold red]🛑 Exécution de la boucle annulée suite à une erreur fatale précedente (ex: plus de crédits).[/bold red]")
            break
            
        batch = words_to_process[i:i + batch_size]
        logger.info(f"\n--- Batch {i//batch_size + 1}/{total_batches} ---")
        
        tasks = [process_word(word, db, semaphore) for word in batch]
        await asyncio.gather(*tasks)
        
        # Safe save after each batch
        logger.info("Saving database...")
        await safe_save_database(DATABASE_FILE, db)
        
    if SHUTDOWN_FLAG:
        console.rule("[bold red]❌ Pipeline Stopped Incompletely")
    else:
        console.rule("[bold green]✅ Pipeline Execution Completed")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning("Execution interrupted by user.")
    except Exception as e:
        logger.exception(f"Unhandled exception during execution: {e}")
