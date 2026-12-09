# Crave AI

Crave AI turns a craving written in plain words, such as "something spicy under ₹150", into a ranked list of dishes.

## How picks are chosen

First the request is turned into filters: cuisines, flavours, a price ceiling, diet and whether the food is needed now. Then hard constraints remove anything the student cannot or will not eat: diet, allergies, dislikes, the price ceiling and, when asked, restaurants that are closed. Only the dishes that pass are ranked.

The ranking combines preference match, budget fit, availability and nutrition. When an approved learning model exists, it adjusts the preference part using the student's own history, but it can only reorder dishes that already passed every hard constraint. At most two dishes come from the same restaurant.

## Without an AI provider

If no AI provider is configured or the daily AI limit is reached, a rule-based parser understands the request and the app says so. Recommendations still work.
