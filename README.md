# GRE Vocabulary Database Builder

Ce projet contient trois scripts Python asynchrones conçus pour générer et enrichir une base de données de vocabulaire premium de type GRE :
1. **`gre_builder_ultimate.py`** : Prend en entrée une liste de mots bruts, utilise l'API OpenAI (GPT-4o) pour extraire des définitions structurées, la phonétique, des traductions, des concepts mnémotechniques et l'étymologie, tout en générant des fichiers audios natifs de haute qualité (TTS) grâce à l'API ElevenLabs.
2. **`gre_enricher.py`** : Enrichit la base pré-existante avec des cas de pratique directement formatés pour des exercices GRE officiels (Text Completions de 1 à 3 trous, et Sentence Equivalence) en y incluant les bonnes réponses et des mots perturbateurs (distractors) de haut niveau.
3. **`gre_gap_analyzer.py`** : Analyse la base pour extraire tout le vocabulaire généré (perturbateurs et synonymes), le compare avec les mots déjà possédés, et exporte la différence. Idéal pour faire grandir la BDD organiquement.

## 🌟 Fonctionnalités Principales
- **Traitement Asynchrone** : Exécution rapide et simultanée des requêtes avec limitation de la concurrence pour respecter les quotas des APIs `(asyncio, aiohttp, aiofiles, tqdm)`.
- **Auto-Correction** : Corrige automatiquement l'orthographe en cas de faute de frappe dans la liste de mots fournie de baser.
- **Reprise Automatique (Resilience)** : Si un script est coupé (erreur réseau, quotas api dépassés, annulation), il ignore automatiquement les mots déjà traités pour reprendre là où il s'est arrêté.
- **Sécurité des données** : Protège contre la corruption JSON en sauvegardant atomiquement via un fichier temporaire.
- **Interface Console** : Logs enrichis et clairs (barres de progression via `tqdm_asyncio` pour la partie enrichissement).

## ⚙️ Prérequis

Assurez-vous d'avoir installé **Python 3.8 ou une version supérieure** sur votre machine.

## 🚀 Installation & Configuration

Suivez les étapes ci-dessous depuis l'invite de commande (terminal) dans le dossier du projet :

### 1. Créer l'environnement virtuel (venv)
Il est recommandé d'utiliser un environnement virtuel pour isoler les dépendances.

**Sur Windows :**
```bash
python -m venv venv
```

**Sur macOS / Linux :**
```bash
python3 -m venv venv
```

### 2. Activer l'environnement virtuel

**Sur Windows :**
```bash
venv\Scripts\activate
```

**Sur macOS / Linux :**
```bash
source venv/bin/activate
```
*(Vous devriez voir `(venv)` apparaître au début de l'invite de commande).*

### 3. Installer les dépendances
Installez toutes les bibliothèques requises avec la commande suivante :
```bash
pip install -r requirements.txt
```

### 4. Configurer les variables d'environnement (.env)
Le script utilise un fichier `.env` pour stocker de façon sécurisée vos clés d'API. 
Si ce n'est pas déjà fait, créez un fichier nommé exactement `.env` au dossier racine du projet et ajoutez le contenu suivant :

```env
OPENAI_API_KEY=votre_cle_api_openai_ici
ELEVENLABS_API_KEY=votre_cle_api_elevenlabs_ici
```

## ▶️ Utilisation

Avant de lancer le script, assurez-vous que :
1. Le fichier `.env` est bien configuré avec vos clés.
2. Le fichier **`initial_words_list.txt`** est présent dans le même dossier. (Il doit contenir un mot d'anglais par ligne).

Lancez simplement le script avec Python :
```bash
python gre_builder_ultimate.py
```

### Étape 2 : Enrichissement des mots en Exercices (Text Completion & Sentence Equivalence)
Une fois la base de données initialisée, vous pouvez générer les exemples d'examens (avec bonnes et mauvaises réponses) avec le second script :
```bash
python gre_enricher.py
```

### Étape 3 : Gap Analysis (Croissance organique)
Si vous souhaitez récolter tous les mots piégeurs (distractors) que l'IA a inventés pour les exercices et qui ne sont **pas** encore dans votre BDD principale, exécutez le script d'analyse :
```bash
python gre_gap_analyzer.py
```
Cela créera le fichier `gap_words_list.txt`. Vous pourrez copier ces nouveaux mots vers votre `initial_words_list.txt` pour relancer l'Étape 1 et obtenir ainsi une base infiniment grandissante de vocabulaire GRE.

### Fichiers de sortie :
- **`gre_database_premium.json`** : Contient tous les objets JSON de votre base de dictionnaire avec toutes les métadonnées et la section `practice_questions`. 
- **Dossier `audio/`** : Ce répertoire sera créé automatiquement et contiendra les fichiers `.mp3` de prononciation pour chaque mot généré.
