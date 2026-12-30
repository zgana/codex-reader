# Match code highlighting to reader themes

Select fenced-code colors in CSS using the current Theme and Appearance settings. Start with Pygments `default` and `github-dark` for Default, and `gruvbox-light` and `gruvbox-dark` for Gruvbox. For Catppuccin, start with the Default pair and adapt a small set of token colors to Latte and Mocha. Check contrast on the actual code block backgrounds and adjust low-contrast colors such as Gruvbox comments.

## Done when

- Default, Catppuccin, and Gruvbox each have readable light and dark highlighting for common tokens, including comments, strings, and keywords.
- Changing Theme or Appearance recolors existing blocks immediately. System appearance follows the browser preference, and new messages use the same colors as existing messages.
- The fenced-code styles are scoped to transcript messages. Check patch diffs for readable syntax and distinct added and removed lines.
