import json
import os
import shutil

DB_FILE = 'gre_database_premium.json'
BACKUP_FILE = 'gre_database_premium_backup.json'
AUDIO_DIR = 'audio'
DERIV_DIR = 'audio_derivatives'

print(f"Création de la sauvegarde : {BACKUP_FILE}...")
shutil.copy(DB_FILE, BACKUP_FILE)

with open(DB_FILE, 'r', encoding='utf-8') as f:
    db = json.load(f)

derivatives_to_add = {}

words_with_derivs = 0
total_derivs_processed = 0

for root_word, data in db.items():
    if 'derivatives' in data and data['derivatives']:
        words_with_derivs += 1
        for deriv_key, deriv_data in data['derivatives'].items():
            
            # Gestion du fichier audio
            old_audio_path = deriv_data.get('audio_file')
            if old_audio_path and os.path.exists(old_audio_path):
                new_audio_path = os.path.join(AUDIO_DIR, f"{deriv_key}.mp3").replace('\\\\', '/')
                try:
                    shutil.move(old_audio_path, new_audio_path)
                    deriv_data['audio_file'] = new_audio_path
                except Exception as e:
                    print(f"Erreur lors du déplacement de l'audio pour {deriv_key}: {e}")
            
            # Préparation de l'insertion
            derivatives_to_add[deriv_key] = deriv_data
            total_derivs_processed += 1
        
        # Nettoyage de la racine
        del data['derivatives']

# On supprime également les clés 'derivatives' vides s'il y en a
for root_word, data in db.items():
    if 'derivatives' in data:
        del data['derivatives']

# Ajout à la racine
db.update(derivatives_to_add)

print(f"Mots racines traités : {words_with_derivs}")
print(f"Dérivés réintégrés : {total_derivs_processed}")

with open(DB_FILE, 'w', encoding='utf-8') as f:
    json.dump(db, f, ensure_ascii=False, indent=2)

print("Base de données mise à jour.")

# Suppression du dossier audio_derivatives s'il est vide
if os.path.exists(DERIV_DIR):
    try:
        shutil.rmtree(DERIV_DIR)
        print(f"Dossier {DERIV_DIR} supprimé.")
    except Exception as e:
        print(f"Impossible de supprimer le dossier {DERIV_DIR}: {e}")

print("Opération terminée avec succès.")
