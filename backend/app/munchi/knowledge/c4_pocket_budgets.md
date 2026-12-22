# Pocket (budgets)

What the student sees ( /pocket ): a monthly food budget, an optional weekly limit, a daily target and an alert threshold (e.g. 80%); expenses logged by hand or added when they confirm a recommended dish; charts by day and category; a "what can I afford" view; and the ML month-end forecast card (B3).

How the numbers are calculated (always from stored expenses, never by an AI):

remaining this month = monthly limit − spent this month safe daily spend = (remaining + spent today) ÷ days left in the month, including today

Four kinds of alert: monthly budget exceeded (danger), alert threshold crossed (e.g. "82% of budget used, ₹540 left for 9 days"), over this week's limit, and today's target crossed.

The safe daily spend also caps Crave AI and the Budget agent when the student doesn't state an amount.

Expense categories: meals, snacks, beverages, late night, groceries, dining out, Last Call, experiences.

Where: frontend/src/app/(app)/pocket/ · backend/app/api/pocket.py · services/budget_engine.py · tables budgets , expenses
