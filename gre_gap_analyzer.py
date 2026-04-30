import json
import re
from collections import defaultdict
from nltk.stem import SnowballStemmer

DATABASE_FILE = "gre_database_premium.json"
OUTPUT_FILE = "gap_words_list.txt"

def clean_word(word: str) -> str:
    """Nettoie le mot en enlevant les espaces, la ponctuation et en le mettant en minuscule."""
    if not word:
        return ""
    w = word.strip().lower()
    # Si c'est une locution verbale ou une phrase (contient un espace), on l'ignore
    if ' ' in w:
        return ""
    # Ne conserver que les lettres alphabetiques
    w = re.sub(r'[^a-z]', '', w)
    return w

def extract_all_generated_words(practice_questions: dict) -> set:
    """Extrait absolument tous les mots lexicaux générés par GPT (distractors + réponses)."""
    words = set()
    
    tc = practice_questions.get("text_completions", {})
    for level in ["one_blank", "two_blanks", "three_blanks"]:
        level_data = tc.get(level, {})
        for blank in level_data.get("blanks", []):
            words.add(clean_word(blank.get("correct_answer", "")))
            for d in blank.get("distractors", []):
                words.add(clean_word(d))
    
    se = practice_questions.get("sentence_equivalence", {})
    for ans in se.get("correct_answers", []):
        words.add(clean_word(ans))
    for d in se.get("distractors", []):
        words.add(clean_word(d))
        
    return {w for w in words if w}

def main():
    print(f"Chargement de {DATABASE_FILE}...")
    try:
        with open(DATABASE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"Erreur : {DATABASE_FILE} introuvable.")
        return

    stemmer = SnowballStemmer("english")
    
    root_words_stems = set()
    all_generated_words = set()

    # 1. Extraction et calcul des racines (stems) pour la BDD Principale
    for word_key, details in data.items():
        cw = clean_word(word_key)
        if cw:
            root_words_stems.add(stemmer.stem(cw))
        
        if "practice_questions" in details:
            generated_words = extract_all_generated_words(details["practice_questions"])
            all_generated_words.update(generated_words)

    # 2. Logique de Clustering NLP (NLP Stemming Grouping)
    stem_groups = defaultdict(list)
    
    for word in all_generated_words:
        if len(word) < 3: # Ignorer les particules de 1 ou 2 lettres
            continue
            
        word_stem = stemmer.stem(word)
        
        # Filtre absolu : si la racine est déjà connue de la BDD, on écarte TOUTE la déclinaison
        if word_stem in root_words_stems:
            continue
            
        # Si la racine est inédite, on l'ajoute à son groupe de stem
        stem_groups[word_stem].append(word)

    # 3. Sélection du représentant (le mot le plus court) pour chaque racine
    gap_words = []
    for stem, words_in_group in stem_groups.items():
        # Sélection intelligente: on prend le mot le plus court du groupe
        best_representative = min(words_in_group, key=len)
        gap_words.append(best_representative)
        
    gap_words.sort()

    print("-" * 40)
    print("Rapport NLP du Gap Analysis :")
    print(f"- Total des racines dans ta BDD (stems connus) : {len(root_words_stems)}")
    print(f"- Total des mots uniques utilisés par GPT : {len(all_generated_words)}")
    print(f"- Mots dérivés d'une racine connue écartés automatiquement = OUI")
    print(f"- Groupes morphologiques inédits identifiés : {len(stem_groups)}")
    print(f"- Volume final après élection d'un représentant : {len(gap_words)}")
    print("-" * 40)

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        for w in gap_words:
            f.write(f"{w}\n")

    print(f"Traitement terminé ! Les {len(gap_words)} mots essentiels ont été sauvegardés dans '{OUTPUT_FILE}'.")

if __name__ == "__main__":
    main()
