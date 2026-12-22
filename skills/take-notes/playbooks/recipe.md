---
layout: recipe
label-en: recipe
label-es: receta
when: a dish — ingredients with quantities and a method with times
---

# Genre — recipe

The playbook for a source that is **a dish**: ingredients with quantities and a method with times. The note is a page in the user's own cookbook — kept to cook from, and found again months later by what kind of dish it is and how long it takes. It is not a study note about cooking: no takeaway, no glossary.

Pass `--genre recipe` in Step 5. The template lifts the card and the ingredients out of the body on its own, numbers the steps 1 to N with a video's timestamp under each number: write each step without a number.

**What the author stated is the recipe**, copied as said, changed only as *Language* says for a translation or a °F temperature. You assign two things yourself: the category, from the closed list under *Sections*, and the marked fills of *Filling the method*.

## Extract

A recipe needs quantities, times and yield, and Step 1's fetch states them least exactly: a transcript says *a splash of oil*, and `WebFetch` is a model that can paraphrase *200 g* away. Before writing, gather them from where they are stated most exactly.

1. **A web page — its structured data.** Most recipe sites embed a schema.org `Recipe` for search engines:

   ```bash
   uv run "${SKILL_DIR}/scripts/structured.py" "<url>"
   ```

   Exit 0 prints it: ingredients verbatim, instructions, tips, video clips, yield, times, category, cuisine, nutrition, image. Exit 3 (the page has none) or 2 (the fetch failed, usually bot protection) is not a failure — go on with what `web.md` returned.
2. **A video — its description and chapters.** `transcript.py` already printed them under `## Description` and `## Chapters`. Cooking channels write the exact quantities in the description, and a short video (a reel, a short) often carries the whole recipe there. Chapters mark where each step starts.
3. **A video — the finished dish, for the poster.** The thumbnail is a title card more often than the dish: words over the food, or every dish of a multi-dish video at once. The dish is almost always shown plated right after the last step, so look there, in one image. Once the steps are mapped to the transcript, run:

   ```bash
   uv run "${SKILL_DIR}/scripts/cover.py" sheet "<url-or-file>" --from <second the last step starts>
   ```

   It fetches only the next minute, video only, and tiles a frame every 2 s into one contact sheet. Read the `sheet:` image it prints and choose the cell that shows the finished dish whole: plated, in focus, no hands or captions over it. Count cells left to right, then top to bottom; the legend under `grid:` numbers them. Then cut it out:

   ```bash
   uv run "${SKILL_DIR}/scripts/cover.py" pick --out-dir <the out-dir it printed> --cell <n>
   ```

   and pass the `cover:` path as `--thumbnail` in Step 5. The renderer embeds the image into the note, so the temporary folder does not need to stay. No cell shows the dish: run `sheet` once more with `--from` at the legend's last time. Still none: pass the thumbnail the guide reported. Two sheets at most, since frames are where the token cost lives. With one note per dish (*Several dishes in one source*), each note's window starts at its own dish's last step.

Then take each field from the **first** place in its row that has it:

| Field | From, in order |
|---|---|
| Ingredients — quantity, unit, state, component | structured *Ingredients* → the page's own recipe card → the video description → the transcript |
| Steps — action, time, heat, the cue it is done, the warning | the page's text or the transcript, which carry the cues and warnings → structured *Instructions* for order and times |
| *Yield* | structured *Yield* → the source's text |
| *Total time* | structured *Total time* → the source's text → the sum of the times it states |
| *Active time* | the source's own words → structured *Prep time*, only when the source says nothing else |
| *Setup* — oven °C and mode, tin size, appliance | the text or transcript → structured *Tools* |
| Tips — substitutions, storage, make-ahead | the author's notes around the recipe, the transcript → structured *Tips* |
| *Cuisine*, *Diet*, *Nutrition* | structured data, or a claim the source makes in words |
| Gallery photos | the images `web.md` returned → structured *Image* |
| Poster, for a video | the cell `cover.py` cut out → the thumbnail the guide reported |

- **Two places disagree** — the structured data says 200 g, the author says 250 g on camera: the author's own words in the primary source win, and the disagreement goes in *Gaps*. Structured data is often filled in by a plugin after the fact.
- **Several dishes in one source.** The components of one dish (the dough and the filling, a main and its sauce) are one recipe, an `<h3>` per component. Separate dishes (a video of three weeknight dinners) are one note each: one Step 5 run per dish, titled with the dish's name, each with only its own steps and timestamps. A focus that names one dish narrows it to that one.
- **No quantities anywhere** — still a recipe. Each ingredient line says what the source said (*a handful of*), and *Gaps* names what it leaves open.

## The video link opens at the recipe

For a YouTube video, pass Step 5 `--url "https://youtu.be/<ID>?t=<s>s"` instead of the bare canonical URL, so the poster and every link to the video start where the recipe does, past the intro, the sponsor and the chat. `<s>` is the start of the dish's chapter, or, with no chapter for it, of the first transcript line that lists its ingredients or starts preparing them. With one note per dish, each link opens at its own dish. It replaces any `t=` the URL you were given carried. `--video-id` stays the bare ID.

## Filling the method

Extraction can leave the method short of what a cook needs at the stove, in two ways. Fill both, and the card's *Active time*, *Total time* and *Setup*. Ingredient quantities stay exactly as the source gave them, vague ones included (*a handful of*): a guessed gram makes a different dish.

- **A value missing from a step:** a cooking time, a heat level, an oven setting, a pan size, a doneness cue. Every cooking step ends up with a time and every step on the hob with a heat level, so estimate the ones the source skips.
- **A technique named but never shown.** The source says the tomatoes are *blanched and peeled*, the butter *clarified*, the eggs *tempered*, the case *blind-baked*, and moves on: the result appears on screen, the how does not. A cook who has never done it is stuck at that line. Write the technique out as a step of its own, the 2–4 actions it takes with their time and cue (*score a cross in the base, 20–30 s in boiling water, straight into iced water, the skin slips off from the cut*), and place it where the cook has to do it: before the step that uses its result, or at the start when it is prep that step assumes done. Water, ice or salt the technique itself uses go in the step's sentence, not in *Ingredients*. A technique the source does show, however briefly, is not a fill.

1. **Look, in order:** the author's own page for the same recipe when the source links one (via `WebFetch`) → the source's own text elsewhere → the standard method for that exact dish, from cooking knowledge. A named technique you cannot find in the author's words is written from the standard method for that technique.
2. **Mark every fill** with `<span class="auto" title="…">✦</span>`. The `title` names what was added and its basis in a few words (*Heat: typical for this dish*). The mark follows the value and leaves the author's words untouched:
   - a value: right after it, in a step or a card `<dd>`;
   - an added step: at the end of its `<strong>`, `<li><strong>Blanch and peel the tomato <span class="auto" title="Step added: the author blanches it but does not show how">✦</span></strong> — …</li>`. A video step's timestamp links to where the source names the technique; with no such moment, leave the link out.
3. **Log every fill in *Gaps***, one line each, opening with the mark: `<li><span class="auto">✦</span> <strong>Step 4 heat</strong> — medium, typical for this dish; the author gives none</li>`, or for an added step `<li><span class="auto">✦</span> <strong>Step 2, blanching</strong> — the author says the tomato is blanched and peeled but does not show how; standard method</li>`. Name a fetched page as the basis; call knowledge *typical for this dish*, or *standard method* for a technique. Close *Gaps* with the legend `<p><span class="auto">✦</span> Filled in by the agent: not in the original recipe.</p>`. Any mark makes *Gaps* mandatory.
4. **Ground every fill.** Prefer a range or a cue to false precision (*6–8 min, until golden*). What you cannot ground stays *Not stated* and goes to *Gaps* without a mark.
5. **The source wins.** A fill occupies a blank only: if the author says 10 min, the step says 10 min, and if the author shows how they blanch, the step is theirs.

Done when every cooking and waiting step has its `time` chip, every step on the hob its `heat` chip, every oven step its `setting` chip, no preparation step has any, every chip value the source does not state has its ✦ right after it, every technique the method relies on is shown either by the source or by a marked step, the *Setup* the method depends on is on the card, and every mark has its line in *Gaps*.

## Sections

Mandatory, in this order:

1. `<h2>Description</h2>` — 2–4 sentences: the dish, where it comes from, what this version does differently, and why it is worth keeping. Opens with a `<p>`: the gallery card quotes it.
2. `<h2>Card</h2>` — the facts, as one `<dl class="facts">`, one `<dd>` per `<dt>`. Short values — the template sets them as a ticket. Three parts, in this order:

   **The core — every recipe, always these five labels**, so the cards compare across the archive. When the source does not give one, write *Not stated* (*No indicado*) rather than drop the row. *Active time*, *Total time* and *Setup* are the exception: *Filling the method* estimates and marks them:

   | Field | What goes in it |
   |---|---|
   | *Category* | one of the list below, assigned by you |
   | *Yield* | in the source's own words: *4 servings*, *1 loaf*, *24 cookies*, *2 jars* |
   | *Active time* | hands-on time — what decides whether you cook it on a weekday |
   | *Total time* | wall-clock start to plate, rests and proofs included |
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
3. `<h2>Ingredients</h2>` — a `<ul class="ingredients">`, quantity in `<strong>`, then the ingredient and its state: `<li><strong>200 g</strong> flour, sifted</li>`. The state matters as much as the amount — *very ripe*, *room temperature*, *melted*. **Keep the source's units as written**: a cup of flour and a cup of sugar weigh different things, so a converted gram is a guess. When the dish has components (the dough, the filling), an `<h3>` per component, each with its own `<ul class="ingredients">`.
4. `<h2>Steps</h2>` — an `<ol class="steps">`, one `<li>` per step, as many as the source's method has, the ones *Filling the method* adds included. Merge only trivial actions; split only a step that holds two separate times or two heats:

   ```html
   <li><a href="https://youtu.be/<ID>?t=754s">12:34</a> — <strong>Brown the onion</strong> — Medium heat, stirring every minute, until the edges turn deep gold; pale onion makes a flat sauce. <span class="time">12 min</span> <span class="heat" data-level="3">medium heat</span></li>
   ```

   The timestamp link opens the step when the source is a video (absolute `?t=<seconds>s`), or when the structured data's *Video clips* give that step a URL (link it, with the clip's time as the text); otherwise leave it out. The `<strong>` names the action; the sentence says **how, the cue that it is done, and the warning** where the source gives one — what you need with your hands full, not the theory. Close with the step's chips, which the template draws as a small icon and a number:

   | Step | Chips |
   |---|---|
   | **Preparation** — nothing on heat: washing, chopping, mixing, shaping, plating | none; a duration the author gave stays in the sentence |
   | **Cooking** — hob, oven, fryer, pressure cooker, microwave | `<span class="time">12 min</span>`, always |
   | …on the hob (pan, pot, griddle) | and `<span class="heat" data-level="3">medium heat</span>`, always |
   | …in the oven | and `<span class="setting">220 °C, fan</span>`, always |
   | **Waiting** — resting, proofing, marinating, chilling | `<span class="time">2 h</span>`, always |

   `data-level` is the heat on a scale of 1 to 5. The page draws the level and not the text, which stays for screen readers and exports, so write it as the author's own words for the heat:

   | Level | Heat |
   |---|---|
   | 1 | low, the gentlest flame |
   | 2 | medium-low, a simmer |
   | 3 | medium |
   | 4 | medium-high |
   | 5 | high, a rolling boil |

   An author's own dial (*7 of 9*) maps to the nearest level; name the dial setting in the sentence too, so the cook sees it. **Every chip value you worked out yourself carries the mark**, right after its chip, as *Filling the method* says: a time, a heat level or an oven setting the source never states, a waiting time included. A cue is not a statement: a level read off *until it boils* is yours. Turning the author's own *medium-low* into level 2 is not.

   ```html
   <span class="time">10 min</span> <span class="auto" title="Time: typical for this dish">✦</span> <span class="heat" data-level="2">medium-low heat</span> <span class="auto" title="Heat: typical for this dish">✦</span>
   ```

Optional — include only when the source actually earns it, never as an empty heading:

- `<h2>Tips</h2>` — a `<ul class="tips">` of `<li><strong>tip</strong> — why it works</li>`: the source's substitutions, doneness cues, make-ahead and storage. Up to 6 items, each one the source said; a source that says none gets no section.
- `<h2>Gallery</h2>` — up to 6 `<figure><img src="…" alt="…"><figcaption>…</figcaption></figure>` with the source's own photos of the stages or the finished dish (`web.md` returns them; verify each URL serves an image). For a video, skip it: the poster is in the masthead and every step already links to its minute.
- `<h2>Gaps</h2>` — a `<ul class="gaps">` of what you would trip over cooking from the source: amounts never measured (*a glass*, *a splash*), a missing tin size, no doneness test, times that contradict each other, a step skipped on screen. One `<li>` each, saying what is missing and what it decides. Filled values are logged here as *Filling the method* says.

## Blocks

The genre's class vocabulary — the one exception to `## Rules`' "no classes":

- `facts` on the card's `<dl>`, `ingredients` on each ingredient `<ul>`, `steps` on the method `<ol>`. The template lifts **the section** that holds each one, so each belongs to exactly one section — *Ingredients* may hold several `ul.ingredients`, one per component.
- `tips` on the Tips `<ul>` and `gaps` on the Gaps `<ul>`: the template styles those sections by class, so the note's language does not matter.
- `<span class="time">`, `<span class="heat" data-level="1…5">` and `<span class="setting">` inside a step, and `<span class="auto" title="…">✦</span>` for an agent fill, in a step (an added step's `<strong>` included), a card `<dd>` or *Gaps*. Nothing else: no inline `style`, no other classes.

## Language

When the source and the note differ in language, translate ingredient names, their state and the step text. Quantities stay as written, and so do *cup*, *oz* and *lb*; spoon measures take the note language's abbreviation (*tbsp* → *cda*). An ingredient with no exact local equivalent keeps the original in parentheses: *nata para montar (heavy cream)*.

A °F temperature is written in °C with the source's figure after it, *175 °C (350 °F)*, wherever it appears: card, steps, tips. An oven setting rounds to the nearest 5 °C; a thermometer reading (meat, oil, sugar) rounds up to the next degree. This is arithmetic, not a fill: no ✦.

Headings and card labels are in the note's language — *Descripción, Ficha, Ingredientes, Pasos, Trucos, Galería, Errores detectados*; *Categoría, Rinde, Tiempo activo, Tiempo total, Montaje*, and *Desayuno, Entrante, Principal, Guarnición, Picoteo, Postre, Pan y masas, Salsa y conserva, Bebida*. Structure unchanged. The icon's legend reads *Rellenado por el agente: no figura en la receta original*, and each mark's `title` is in Spanish too.
