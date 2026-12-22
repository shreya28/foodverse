# Munchi and its AI team

Munchi is FoodVerse's built-in AI companion: the animated character in the corner of every page. It welcomes students, explains every feature, gives guided tours of the website and answers technical questions about how FoodVerse is built. Munchi only explains and guides. It cannot order food, spend money, change a student's data or take any action on their behalf.

## How Munchi answers a message

Munchi is a parent agent (an orchestrator). For every message it: (1) reads the message and the page the student is on, (2) decides the intent, (3) chooses which specialist agents to call, at most two per message, (4) gives each one the relevant context, (5) collects their findings, (6) checks them, and (7) writes one friendly answer in its own voice. The student only ever talks to Munchi; the specialists work behind the scenes.

Planning uses an LLM that must reply with a JSON plan, which is validated against the registry of six agents. If no LLM is available, keyword rules choose the agents instead. Each specialist answers from the FoodVerse knowledge base (looked up with the same hybrid RAG search FoodVerse uses elsewhere) and from read-only tools. Its findings carry the sources they came from, and Munchi's final answer is written only from those findings.

## The six specialist agents

Tour Guide agent: explains the website page by page, the navigation and how to use each feature, and runs the interactive guided tour.

Technical Architect agent: explains the frontend, backend, database, authentication, APIs and the frameworks and libraries used, from the verified architecture documents.

Food Explorer agent: explains the food features (24/7 Discover, Crave AI, Food DNA, Last Call, Experiences, NutriLens) and can read live catalogue facts, such as how many dishes are in the catalogue and how many restaurants are open at the current campus time.

Website Assistant agent: handles general questions and help with navigating the app, and suggests which page to open next.

Knowledge agent: retrieves passages from the knowledge base for grounded, cited answers. Other specialists use it too.

System Analyst agent: explains how the parts talk to each other: request and response cycles, data flow, the event pipeline and the engineering decisions behind them.

## The LLM providers behind Munchi

Munchi's backend supports five LLM providers through one adapter layer: Google Gemini, xAI Grok, OpenRouter, Groq and a local Ollama model. They are tried in a configured priority order; if one fails, times out or is rate-limited, the next one is tried. An administrator can change the order. Providers without a configured key are skipped. Ollama runs on a developer's own computer for free and is not available on the hosted website. API keys live only in the backend's environment settings and never reach the browser. Every model call is logged with its provider, model, token counts and timing, never the message text.

If every provider is unavailable, or the daily AI allowance is used up, Munchi still answers from the knowledge base directly, in simpler words.

## Conversations and privacy

Conversations with Munchi are stored per student and only that student can read them. A student can clear a conversation at any time, which deletes it. Munchi sends the student's message and recent conversation to the LLM provider, but never their name, email, budget or other account details. Students should not share personal details in the chat.

## What FoodVerse is not

FoodVerse is an independent student concept prototype built for Swiggy's Food for Thought student challenge. It is not an official Swiggy product or service. In demo mode the restaurants, dishes and prices are simulated sample data for the SRMIST Kattankulathur campus.
