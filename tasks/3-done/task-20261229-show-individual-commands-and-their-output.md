# Show individual commands and their output

Give each command in a recognized command call or `exec` batch a readable label and its own output. Check real rollouts to see when commands and output blocks can be paired by position. Compare sequential and parallel batches, and check whether wrapper messages, failed commands, or pending results affect alignment. Use recorded command data when it gives a clearer label.

## Done when

- A supported batch shows each command in call order with its corresponding output, including when commands complete in a different order if the rollout provides a reliable pairing.
- Calls with ambiguous or unsupported output stay readable as a single call with the original input and result. In a live transcript, a pending result can fill in without disturbing open details.

The reader supports direct `exec_command` calls and `exec` scripts that print one result per literal command in sequence or iterate the result array from `Promise.all` or `Promise.allSettled`. Calls that print in completion order, mix tool types, or yield to a separate `wait` call retain their raw view.
