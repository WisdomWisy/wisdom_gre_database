import asyncio
import json
import os
import logging
from typing import List, Optional
from pydantic import BaseModel
from openai import AsyncOpenAI
from tenacity import retry, wait_random_exponential, stop_after_attempt, retry_if_exception_type
from tqdm.asyncio import tqdm_asyncio
import openai

# Configuration du logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Modèles Pydantic pour la requête structurée OpenAI

class BlankChoices(BaseModel):
    correct_answer: str
    distractors: List[str]

class TextCompletionLevel(BaseModel):
    question_text: str
    blanks: List[BlankChoices]

class TextCompletions(BaseModel):
    one_blank: TextCompletionLevel
    two_blanks: TextCompletionLevel
    three_blanks: TextCompletionLevel

class SentenceEquivalence(BaseModel):
    question_text: str
    correct_answers: List[str]
    distractors: List[str]

class GREPracticeQuestions(BaseModel):
    text_completions: TextCompletions
    sentence_equivalence: SentenceEquivalence

# Configuration de base
DATABASE_FILE = "gre_database_premium.json"
DATABASE_TMP_FILE = f"{DATABASE_FILE}.tmp"
BATCH_SIZE = 10
MAX_CONCURRENT_REQUESTS = 10  # Pour ne pas surcharger l'API

# On instancie le client OpenAI asynchrone (s'assure que OPENAI_API_KEY est bien configuré via .env par l'utilisateur ou environ)
# Si dotenv est nécessaire, il faut l'importer et charger
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

client = AsyncOpenAI()

SYSTEM_PROMPT = """You are a GRE test prep expert and a master of high-level English vocabulary.
Your task is to generate GRE practice questions for a given "target word".

You must output exactly according to the provided JSON schema.

Rules for Text Completions:
1. Generate one 1-blank question, one 2-blank question, and one 3-blank question.
2. The target word MUST be the correct answer for one of the blanks in ALL three questions.
3. For multi-blank questions, the other correct answers must also be high-level GRE vocabulary words.
4. Distractors (wrong answers) must be highly plausible, grammatically correct, and use high-level GRE vocabulary.
   - For 1-blank: Provide exactly 4 distractors.
   - For 2-blank and 3-blank: Provide exactly 2 distractors per blank.
5. Represent blanks strictly with 6 underscores: '______'.
6. Sentences must mimic the official ETS GRE style (academic, formal, containing pivot words like 'however', 'moreover', 'belies').

Rules for Sentence Equivalence:
1. Generate one sentence with a single blank ('______').
2. Provide exactly 2 correct answers: one MUST be the target word, and the other MUST be a GRE-level synonym that produces the exact same sentence meaning.
3. Provide exactly 4 distractors (wrong choices) that use GRE-level vocabulary.

Do not include any extra text; output ONLY the JSON structure."""

@retry(
    wait=wait_random_exponential(min=1, max=60),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type((openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError))
)
async def generate_practice_questions(target_word: str) -> GREPracticeQuestions:
    """Appelle GPT-4o pour générer les questions associées à un mot."""
    response = await client.beta.chat.completions.parse(
        model="gpt-4o-2024-08-06",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Generate GRE questions for the target word: '{target_word}'"}
        ],
        response_format=GREPracticeQuestions,
    )
    return response.choices[0].message.parsed

async def process_word(word_obj: dict, semaphore: asyncio.Semaphore) -> bool:
    """Traite un seul mot: vérifie s'il doit être mis à jour, puis appelle l'API."""
    if "practice_questions" in word_obj:
        return False  # Déjà traité

    target_word = word_obj.get("word")
    if not target_word:
        return False

    async with semaphore:
        try:
            practice_questions = await generate_practice_questions(target_word)
            word_obj["practice_questions"] = practice_questions.model_dump()
            return True
        except Exception as e:
            logger.error(f"Erreur pour le mot '{target_word}': {e}")
            return False

def save_database(data: list):
    """Sauvegarde de façon atomique la base de données."""
    try:
        with open(DATABASE_TMP_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(DATABASE_TMP_FILE, DATABASE_FILE)
    except Exception as e:
        logger.error(f"Erreur lors de la sauvegarde: {e}")

async def main():
    if not os.path.exists(DATABASE_FILE):
        logger.error(f"Fichier {DATABASE_FILE} introuvable.")
        return

    logger.info(f"Chargement de la base de données depuis {DATABASE_FILE}")
    with open(DATABASE_FILE, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # Si c're un dictionary (clé = mot ou id), on extrait les valeurs (les objets word)
    if isinstance(data, dict):
        words_to_process = [v for k, v in data.items() if "practice_questions" not in v]
    else:
        words_to_process = [w for w in data if "practice_questions" not in w]

    logger.info(f"Total d'entrées dans la BDD: {len(data)}. Mots à traiter: {len(words_to_process)}.")

    if not words_to_process:
        logger.info("Tous les mots ont déjà été traités ! Fin du script.")
        return

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    
    # On va regrouper la logique pour sauvegarder périodiquement
    pending_saves = 0

    async def worker(word_obj):
        nonlocal pending_saves
        result = await process_word(word_obj, semaphore)
        if result:
            pending_saves += 1
            if pending_saves >= BATCH_SIZE:
                save_database(data)
                pending_saves = 0
        return result

    # Création des tâches
    tasks = [worker(w) for w in words_to_process]
    
    logger.info("Début de l'enrichissement en asynchrone...")
    await tqdm_asyncio.gather(*tasks)

    # Sauvegarde finale
    if pending_saves > 0:
        save_database(data)
    
    logger.info("Enrichissement terminé et base de données sauvegardée correctement.")

if __name__ == "__main__":
    asyncio.run(main())
