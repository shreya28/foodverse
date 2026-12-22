# Food DNA

What the student sees ( /food-dna ): a 7-step onboarding: (1) favourite cuisines, (2) kinds of food they usually want, (3) dietary preference,

(4) allergies and dislikes, (5) spice tolerance, (6) budget per meal and when they eat, (7) nutrition priority. Then an insights dashboard summarising the profile.

How it is used:

Hard rules: diet, allergies and dislikes. A dish that breaks one is never recommended, anywhere.

Soft signals: cuisines, spice level, categories and budget range shape the preference and budget scores.

Cold start for ML: for a new student, Food DNA is the profile the recommender starts from (B3).

Safe defaults: a student who skips onboarding still gets results.

Where: frontend/src/components/food-dna/dna-wizard.tsx · backend/app/api/food_dna.py · services/preference_engine.py · table food_preferences
