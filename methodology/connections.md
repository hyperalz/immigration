# Connections

ONS and the CDC both warn against putting many series on one chart. The Office for National Statistics service manual recommends **small multiples**: the same chart type, repeated, one series each, same years.

For a whole system at a glance, the ONS Data Science Campus uses a **heatmap of z-scores**: each cell is how far that year sits from that series’ own average, in standard deviations. A dark column means several series were unusually high (or low) in the same year. That is co-movement without forcing two units onto one pair of axes.

On the numbers underneath:

- **Percentage change** — rise and fall in the same language (%), still with each panel on its own scale because migration swings harder than prison counts.
- **Pearson on year-to-year changes** — ignores the long climb.
- **Spearman** — the same idea using ranks, so one wild year cannot dominate.
- **Same-direction share** — in what fraction of years both went up or both went down.

Connected scatterplots (Gapminder) are a valid method. They are also easy to misread, so this page does not use them.
