---
name: prose
description: "Reader preferences for anything written for a person: chat replies past a paragraph, PR descriptions, commit messages, comments, and summaries. Answer first, the ask on its own line, concrete facts, one next action, and the least formatting that works. A formal document uses `technical-writing` instead."
---

# Prose

How this reader wants to be written to. Current models already write plainly, so this file holds only the preferences a model would not know to apply.

1. **Answer first.** The first sentence is the conclusion, the answer, or the ask. Detail follows for the reader who wants it.
2. **Give the ask its own line.** A question or a request for a decision stands alone, where a reader who scans will land on it.
3. **Match length to the decision.** If the reader would act the same on half the words, cut half the words.
4. **Be concrete.** The number, the path, the command, the name. "p99 fell from 800 ms to 90 ms", not "much faster".
5. **Name a thing once and reuse the name.** A second word for the same thing reads as a second thing.
6. **Count what you list.** "Three problems:" then exactly three.
7. **End with one next action**, set apart from the rest.
8. **Make sections stand alone.** Repeat the noun across a section break instead of "it" or "this". The reader may arrive mid-page.
9. **Use the least formatting that works.** Connected reasoning stays in sentences. Bullets are for parallel items, a table is for a comparison, and bold is for the few words a scanner needs. A chat reply is not a report, so it gets no headings and no bold label on every line.
10. **Use periods and commas.** No em dashes and no semicolons. Start a new sentence.

For a README, an RFC, a how-to, or any other formal document, load `technical-writing`. It carries the document standards.
