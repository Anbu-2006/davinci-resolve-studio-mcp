# How well it works

Made by `python -m tests.evals.report`.

## Search

Does the search find the right tool for a question?

| Search | Questions | How many | Right first | In the first five | MRR | Goals met |
|---|---|---|---|---|---|---|
| without Resolve's files | tune | 844 | 0.750 | 0.915 | 0.821 | practice |
| without Resolve's files | held_out | 283 | 0.724 | 0.890 | 0.794 | NO |
| without Resolve's files | fresh | 138 | 0.826 | 0.971 | 0.885 | yes |
| with Resolve's files | tune | 844 | 0.754 | 0.919 | 0.822 | practice |
| with Resolve's files | held_out | 283 | 0.721 | 0.894 | 0.795 | NO |
| with Resolve's files | fresh | 138 | 0.826 | 0.964 | 0.886 | yes |
| with the search model | tune | 844 | 0.810 | 0.957 | 0.872 | practice |
| with the search model | held_out | 283 | 0.767 | 0.940 | 0.840 | yes |
| with the search model | fresh | 138 | 0.906 | 0.993 | 0.944 | yes |

Goals: right first 0.70, in the first five 0.90, MRR 0.80. MRR says how high the right answer is: 1 = always first.

What to know about these numbers:
- Without the small search model, the held-out questions miss a goal. The setup offers the model.
- `held_out` has 90 older questions that do very well. The newer ones do worse.
- Two earlier fresh sets were scored once and failed: first 0.484 / 0.794 / 0.623 (126 questions, with Resolve's files), then 0.449 / 0.679 / 0.543
  (156 questions in unusual words). After that the search got examples and a better model, and both sets became practice.
- `fresh` is the third set. It uses everyday words, so it is easier than the second one.
- 26 search phrases that copied held-out questions were found and removed. A test keeps them out.
- One author wrote all questions. Real users may get worse results.

### Questions about motion

150 questions about animation, keyframes, easing and Fusion graphs: 105 to practise, 45 held out. Goals for the held-out ones: right first
0.80, in the first five 0.95.

| Search | Right first | In the first five | Goals met |
|---|---|---|---|
| words only | 0.733 | 0.889 | NO |
| with the search model | 0.778 | 0.978 | first five yes, right first NO |
| 30 newer questions, written after the rules were done | 0.800 | 0.900 | right first yes, first five NO |

- Before the motion rules the held-out set gave 0.489 and 0.844 (with the model): a fixed value of set_item often came first.
- Six held-out questions were replaced, because they were too close to search phrases. The new ones were not used to change the rules.
- The 30 newer questions showed one real fault (the word 'right' in 'from the right side'); it was repaired and they were scored again.
- A fixed value never comes first for a motion question now, and the answer says which motion tools to use.

## Editing jobs

30 of 30 jobs were done as asked; 0 changed something else. See [EVAL_TASKS](EVAL_TASKS.md).

The first run did 23 of 30. Six of the seven were mistakes of the script. One was a real fault: transitions were asked for in the wrong category.
No AI took part. The jobs use simple test pictures, so they do not show taste.

## A model choosing tools

NOT RUN. It needs an API key and costs money. How to run it: `tests/evals/tool_selection.py`.

## Safety

Checked by tests on every change: hidden orders in names, changes without a token, wrong timelines, forbidden folders, keys while another
window is in front, open dialogs, the step limit of the mouse, and the user's keyboard preset after 100 random failures.
