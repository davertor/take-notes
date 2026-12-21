---
layout: recipe
label-en: recipe
label-es: receta
when: a dish — ingredients with quantities and a method with times
---

# Genre — recipe

The body contract for a source that is **a dish**: ingredients with quantities and a method with times. The note is a page in the user's own cookbook — kept to cook from, and found again months later by what kind of dish it is and how long it takes. It is not a study note about cooking: no takeaway, no glossary. Everything in SKILL.md's `## Rules` still applies.

Pass `--genre recipe` in Step 5. The template lifts the card and the ingredients out of the body on its own, numbers the steps, and puts a video's timestamps in the margin — never write step numbers.

**The source's facts stay the source's.** What the author stated is never changed, and an **ingredient quantity** the author left out is never estimated (*a handful of*, as said): a guessed gram is a different dish. What a cook trips over *in the method* is different: a heat, a time, a temperature, a pan size, a doneness cue the author left out. Those you **try to find out and fill in**, and every one carries the agent mark below, so the page always shows what is the author's and what is not. The fields you assign yourself are the category, from the closed list below, and these marked fills.

## Filling what the source leaves open

Only the method, and only what is needed to cook it: step times and heat, oven or pan settings, a doneness cue, and the card's *Active time*, *Total time* and *Setup*. Never an ingredient quantity, never anything the source states.

1. **Look first, in order:** the author's own other pages the source links to (the blog post of the same recipe, via `WebFetch`) → the source's own text elsewhere → the standard method for that exact dish, from cooking knowledge. A figure taken from a page you fetched is named in *Gaps*; one from knowledge is called *typical for this dish*.
2. **Mark every fill** with `<span class="auto" title="…">✦</span>` placed right after the filled value, in a step or a card `<dd>`. The `title` says in a few words what was added and on what basis (*Heat: typical for this dish*). The mark follows the value, never replaces it, and never wraps anything the author said.
3. **Every mark has a line in *Gaps*** (below): what was filled, the value and the basis. *Gaps* is mandatory whenever a mark appears.
4. **Prefer a range or a cue to false precision** (*6–8 min, until golden*), and fill nothing you cannot ground. A field still open stays *Not stated* and is listed in *Gaps*.
5. **A fill that contradicts the source is a bug**: if the author says 10 min, the step says 10 min.

## Extract

A recipe needs quantities, times and yield, and Step 1's fetch states them least exactly: a transcript says *a splash of oil*, and `WebFetch` is a model that can paraphrase *200 g* away. Before writing, gather them from where they are stated most exactly.

1. **A web page — its structured data.** Most recipe sites embed a schema.org `Recipe` for search engines:

   ```bash
   uv run "${SKILL_DIR}/scripts/structured.py" "<url>"
   ```

   Exit 0 prints it: ingredients verbatim, instructions, yield, times, category, cuisine, nutrition, image. Exit 3 (the page has none) or 2 (the fetch failed, usually bot protection) is not a failure — go on with what `web.md` returned.
2. **A video — its description and chapters.** `transcript.py` already printed them under `## Description` and `## Chapters`. Cooking channels write the exact quantities in the description, and a short video (a reel, a short) often carries the whole recipe there. Chapters mark where each step starts.

Then take each field from the **first** place in its row that has it:

| Field | From, in order |
|---|---|
| Ingredients — quantity, unit, state, component | structured *Ingredients* → the page's own recipe card → the video description → the transcript |
| Steps — action, time, heat, the cue it is done, the warning | the page's text or the transcript, which carry the cues and warnings → structured *Instructions* for order and times |
| *Yield* | structured *Yield* → the source's text |
| *Total time* | structured *Total time* → the source's text → the sum of the times it states |
| *Active time* | the source's own words → structured *Prep time*, only when the source says nothing else |
| *Setup* — oven °C and mode, tin size, appliance | the text or transcript → structured *Tools* |
| Tips — substitutions, storage, make-ahead | the author's notes around the recipe, the transcript |
| *Cuisine*, *Diet*, *Nutrition* | structured data, or a claim the source makes in words |
| Gallery photos | the images `web.md` returned → structured *Image* |

- **Two places disagree** — the structured data says 200 g, the author says 250 g on camera: the author's own words in the primary source win, and the disagreement goes in *Gaps*. Structured data is often filled in by a plugin after the fact.
- **Several dishes in one source.** The components of one dish (the dough and the filling, a main and its sauce) are one recipe, an `<h3>` per component. Separate dishes (a video of three weeknight dinners) are one note each: one Step 5 run per dish, titled with the dish's name, each with only its own steps and timestamps. A focus that names one dish narrows it to that one.
- **No quantities anywhere** — still a recipe. Each ingredient line says what the source said (*a handful of*), and *Gaps* names what it leaves open. Quantities are never filled in; the method around them can be.

## Sections

Mandatory, in this order:

1. `<h2>Description</h2>` — 2–4 sentences: the dish, where it comes from, what this version does differently, and why it is worth keeping. Opens with a `<p>`: the gallery card quotes it.
2. `<h2>Card</h2>` — the facts, as one `<dl class="facts">`, one `<dd>` per `<dt>`. Short values — the template sets them as a ticket. Three parts, in this order:

   **The core — every recipe, always these five labels**, so the cards compare across the archive. When the source does not give one, write *Not stated* (*No indicado*) rather than drop the row:

   | Field | What goes in it |
   |---|---|
   | *Category* | one of the list below — the only field you choose |
   | *Yield* | in the source's own words: *4 servings*, *1 loaf*, *24 cookies*, *2 jars* |
   | *Active time* | hands-on time — what decides whether you cook it on a weekday |
   | *Total time* | wall-clock start to plate, rests and proofs included; stated by the source, or the sum of times it states; otherwise a marked fill, as the section above allows |
   | *Setup* | what success depends on beyond the ingredients: oven °C and mode, pan or tin size, appliance. Just the equipment that changes the result |

   **Then the category's own fields**, from this table — only those the source actually gives:

   | Category | Extra fields |
   |---|---|
   | *Breakfast* · *Starter* · *Main* · *Side* · *Snack* | — |
   | *Dessert* | *Bake*, or *Chill* when it sets cold |
   | *Bread & dough* | *Proof*, *Rest* |
   | *Sauce & preserve* | *Storage* — mandatory here, write *Not stated* if absent; yield in ml or jars |
   | *Drink* | — ; *Setup* only when it needs an appliance |

   **Then, optional, only when the source states them:** *Cuisine*, *Diet* (vegetarian, gluten-free… — only a claim the source makes, never one read off the ingredient list), *Storage*, *Nutrition*, *Difficulty*.

   ```html
   <dl class="facts">
     <dt>Category</dt><dd>Bread &amp; dough</dd>
     <dt>Yield</dt><dd>1 loaf</dd>
     <dt>Active time</dt><dd>20 min</dd>
     <dt>Total time</dt><dd>3 h 15 min</dd>
     <dt>Setup</dt><dd>220 °C, 1 kg loaf tin</dd>
     <dt>Proof</dt><dd>2 h</dd>
   </dl>
   ```
3. `<h2>Ingredients</h2>` — a `<ul class="ingredients">`, quantity in `<strong>`, then the ingredient and its state: `<li><strong>200 g</strong> flour, sifted</li>`. The state matters as much as the amount — *very ripe*, *room temperature*, *melted*. **Keep the source's units and never convert them**: a cup of flour and a cup of sugar weigh different things, and a guessed gram is an invented fact. When the dish has components (the dough, the filling), an `<h3>` per component, each with its own `<ul class="ingredients">`.
4. `<h2>Steps</h2>` — an `<ol class="steps">`, one `<li>` per step, 6–15 steps:

   ```html
   <li><a href="https://youtu.be/<ID>?t=754s">12:34</a> — <strong>Brown the onion</strong> — Medium heat, stirring every minute, until the edges turn deep gold; pale onion makes a flat sauce. <span class="time">12 min</span> <span class="setting">medium heat</span></li>
   ```

   The timestamp link opens the step only when the source is a video (absolute `?t=<seconds>s`); leave it out for a page. The `<strong>` names the action; the sentence says **how, the cue that it is done, and the warning** where the source gives one — what you need with your hands full, not the theory. Close with the `<span class="time">` the step takes and the `<span class="setting">` it needs, when the source gives them.
5. `<h2>Tips</h2>` — a `<ul class="tips">` of `<li><strong>tip</strong> — why it works</li>`: the source's substitutions, doneness cues, make-ahead and storage. 3–6 items, each one the source said.

Optional — include only when the source actually earns it, never as an empty heading:

- `<h2>Gallery</h2>` — up to 6 `<figure><img src="…" alt="…"><figcaption>…</figcaption></figure>` with the source's own photos of the stages or the finished dish (`web.md` returns them; verify each URL serves an image). For a video, skip it: the poster is in the masthead and every step already links to its minute.
- `<h2>Gaps</h2>` — a `<ul class="gaps">` of what you would trip over cooking from the source: amounts never measured (*a glass*, *a splash*), a missing tin size, no doneness test, times that contradict each other, a step skipped on screen. One `<li>` each, saying what is missing and what it decides. A gap you filled starts with the mark, `<li><span class="auto">✦</span> <strong>Step 4 heat</strong> — medium, typical for this dish; the author gives none</li>`; a quantity is named and left open. Mandatory once any mark appears, and closed by a line explaining the icon: `<p><span class="auto">✦</span> Filled in by the agent: not in the original recipe.</p>`.

## Blocks

The genre's class vocabulary — the one exception to `## Rules`' "no classes":

- `facts` on the card's `<dl>`, `ingredients` on each ingredient `<ul>`, `steps` on the method `<ol>`. The template lifts **the section** that holds each one, so each belongs to exactly one section — *Ingredients* may hold several `ul.ingredients`, one per component.
- `tips` on the Tips `<ul>` and `gaps` on the Gaps `<ul>`: the template styles those sections by class, so the note's language does not matter.
- `<span class="time">` and `<span class="setting">` inside a step, and `<span class="auto" title="…">✦</span>` for an agent fill, in a step, a card `<dd>` or *Gaps*. Nothing else: no inline `style`, no other classes.

Language: headings and card labels in the note's language — *Descripción, Ficha, Ingredientes, Pasos, Trucos, Galería, Errores detectados*; *Categoría, Rinde, Tiempo activo, Tiempo total, Montaje*, and *Desayuno, Entrante, Principal, Guarnición, Picoteo, Postre, Pan y masas, Salsa y conserva, Bebida*. Structure unchanged. The icon's legend reads *Rellenado por el agente: no figura en la receta original*, and each mark's `title` is in Spanish too.
