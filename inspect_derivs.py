import json

with open('gre_database_premium.json', 'r', encoding='utf-8') as f:
    db = json.load(f)

for word, data in db.items():
    if 'derivatives' in data and data['derivatives']:
        print(f'Found derivatives for root: {word}')
        derivs = list(data['derivatives'].keys())
        print(f'Derivatives keys: {derivs}')
        
        first_deriv_key = derivs[0]
        first_deriv_data = data['derivatives'][first_deriv_key]
        print(f'Audio path: {first_deriv_data.get("audio_file")}')
        break
