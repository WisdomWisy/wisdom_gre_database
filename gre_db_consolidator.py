import json
import os
import shutil
from collections import defaultdict
from nltk.stem import SnowballStemmer

DATABASE_FILE = "gre_database_premium.json"
CONSOLIDATED_FILE = "gre_database_premium_consolidated.json"
LEMMATIZED_WORDS_FILE = "lemmatized_words_list.txt"
AUDIO_DIR = "audio"
AUDIO_DERIVATIVES_DIR = "audio_derivatives"

def main():
    print(f"Chargement de la base de données : {DATABASE_FILE}...")
    try:
        with open(DATABASE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"Erreur : Le fichier {DATABASE_FILE} est introuvable.")
        return

    # Création du dossier pour les audios des dérivés
    if not os.path.exists(AUDIO_DERIVATIVES_DIR):
        os.makedirs(AUDIO_DERIVATIVES_DIR)
        print(f"Dossier {AUDIO_DERIVATIVES_DIR} créé.")

    stemmer = SnowballStemmer("english")
    stem_groups = defaultdict(list)

    # Regroupement par racine (stem)
    for word_key in data.keys():
        cw = word_key.strip().lower()
        if cw:
            word_stem = stemmer.stem(cw)
            stem_groups[word_stem].append(cw)

    consolidated_data = {}
    derivatives_count = 0

    print("Consolidation en cours, veuillez patienter...")
    for stem, words_in_group in stem_groups.items():
        # Tri : on privilégie d'abord le mot le plus court, puis l'ordre alphabétique en cas d'égalité
        sorted_words = sorted(words_in_group, key=lambda x: (len(x), x))
        
        master_word = sorted_words[0]
        derivatives = sorted_words[1:]

        # Copie de l'objet principal
        master_obj = data[master_word].copy()
        
        if derivatives:
            if "derivatives" not in master_obj:
                master_obj["derivatives"] = {}
                
            for derivative in derivatives:
                deriv_obj = data[derivative].copy()
                derivatives_count += 1
                
                # Gestion de l'audio
                old_audio_path = deriv_obj.get("audio_file")
                if old_audio_path:
                    filename = os.path.basename(old_audio_path)
                    new_audio_path = os.path.join(AUDIO_DERIVATIVES_DIR, filename).replace('\\', '/')
                    
                    # Déplacer le fichier physique s'il est encore dans le dossier parent
                    if os.path.exists(old_audio_path):
                        try:
                            shutil.move(old_audio_path, new_audio_path)
                        except Exception as e:
                            print(f"Erreur lors du déplacement de l'audio pour '{derivative}': {e}")
                            
                    # Mettre à jour le chemin dans le JSON
                    deriv_obj["audio_file"] = new_audio_path
                
                # Ajouter à la liste des dérivés du maître
                master_obj["derivatives"][derivative] = deriv_obj
                
        consolidated_data[master_word] = master_obj

    # Sauvegarde de la base consolidée
    print(f"Sauvegarde de la nouvelle base de données dans {CONSOLIDATED_FILE}...")
    with open(CONSOLIDATED_FILE, 'w', encoding='utf-8') as f:
        json.dump(consolidated_data, f, ensure_ascii=False, indent=2)

    # Sauvegarde de la nouvelle liste propre de mots (La Quintessence)
    print(f"Génération de la liste de mots propre dans {LEMMATIZED_WORDS_FILE}...")
    with open(LEMMATIZED_WORDS_FILE, 'w', encoding='utf-8') as f:
        for master_word in sorted(consolidated_data.keys()):
            f.write(f"{master_word}\n")

    print("-" * 40)
    print("Rapport de Consolidation :")
    print(f"- Total des entrées avant consolidation : {len(data)}")
    print(f"- Total des mots racines (Quintessence) : {len(consolidated_data)}")
    print(f"- Total des mots redondants convertis en dérivés : {derivatives_count}")
    print(f"- Les fichiers .mp3 des dérivés ont été déplacés dans '{AUDIO_DERIVATIVES_DIR}/'")
    print("-" * 40)

if __name__ == "__main__":
    main()
