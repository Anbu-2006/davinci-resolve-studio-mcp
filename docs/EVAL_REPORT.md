# How well it works

Made by `python -m tests.evals.report`.

## Search

Does the search find the right tool for a question?

| Search | Questions | How many | Right first | In the first five | MRR | Goals met |
|---|---|---|---|---|---|---|
| without Resolve's files | tune | 739 | 0.758 | 0.920 | 0.826 | practice |
| without Resolve's files | held_out | 238 | 0.706 | 0.899 | 0.787 | NO |
| without Resolve's files | fresh | 138 | 0.833 | 0.978 | 0.894 | yes |
| with Resolve's files | tune | 739 | 0.760 | 0.920 | 0.828 | practice |
| with Resolve's files | held_out | 238 | 0.710 | 0.908 | 0.793 | NO |
| with Resolve's files | fresh | 138 | 0.826 | 0.964 | 0.887 | yes |
| with the search model | tune | 739 | 0.823 | 0.961 | 0.879 | practice |
| with the search model | held_out | 238 | 0.761 | 0.937 | 0.832 | yes |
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

## Editing jobs

30 of 30 jobs were done as asked; 0 changed something else. See [EVAL_TASKS](EVAL_TASKS.md).

The first run did 23 of 30. Six of the seven were mistakes of the script. One was a real fault: transitions were asked for in the wrong category.
No AI took part. The jobs use simple test pictures, so they do not show taste.

## A model choosing tools

NOT RUN. It needs an API key and costs money. How to run it: `tests/evals/tool_selection.py`.

## Safety

Checked by tests on every change: hidden orders in names, changes without a token, wrong timelines, forbidden folders, keys while another
window is in front, open dialogs, the step limit of the mouse, and the user's keyboard preset after 100 random failures.
