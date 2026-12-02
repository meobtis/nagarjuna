# nagarjuna

The Sanskrit of critical editions of works of Nāgārjuna with Tibetan and Chinese: Ye Shaoyong's *Mūlamadhyamakakārikā* and
Li Xuezhu and Ye Shaoyong's *Yuktiṣaṣṭikākārikā* (Sanskrit–Tibetan–Chinese Buddhist Texts Series; Shanghai: Zhongxi Book
Company), Phurtsham's *Ratnāvalī* (Lhasa: Tibetan Classics Publishing House) and Yonezawa's *Vigrahavyāvartanī* (Journal of the Naritasan Institute for Buddhist Studies 31, 2008), for the
[MEOBTIS](https://meobtis.github.io) index of Buddhist texts in Sanskrit.

| File | Edition |
|---|---|
| [mulamadhyamakakarika-ye-2011.md](texts/romanized/mulamadhyamakakarika-ye-2011.md) | Ye Shaoyong (2011), *Mūlamadhyamakakārikā*, Series no. 1: the editor's critical Sanskrit text of all 27 chapters |
| [yuktisastikakarika-li-ye-2014.md](texts/romanized/yuktisastikakarika-li-ye-2014.md) | Li Xuezhu and Ye Shaoyong (2014), *Yuktiṣaṣṭikākārikā*, Series no. 2: the Sanskrit that survives of the verses |
| [ratnavali-phurtsham.md](texts/romanized/ratnavali-phurtsham.md) | Phurtsham (普仓), *Ratnāvalī*: critical edition of the Sanskrit manuscript from Xizang (Drepung manuscript, collated with the Nepalese fragments), all five chapters (504 verses numbered as in the edition) and the manuscript's colophon |
| [yuktisastikavrtti-fragments-li-ye-2014.md](texts/romanized/yuktisastikavrtti-fragments-li-ye-2014.md) | The same volume's appendix: Sanskrit fragments of Candrakīrti's *Yuktiṣaṣṭikāvṛtti* |
| [vigrahavyavartani-yonezawa-2008.md](texts/romanized/vigrahavyavartani-yonezawa-2008.md) | Yoshiyasu Yonezawa (2008), *Vigrahavyāvartanī*: transliteration of the complete Tibet Museum manuscript (7 leaves), verses 1–70 with the author's commentary and colophon |

Together these are the complete set of critical editions of the works of Nāgārjuna that survive in Sanskrit.

Only the Sanskrit is given. The Tibetan and Chinese texts, translations, introductions, notes and apparatus are not
reproduced. Please cite the printed editions. The text was taken from Markdown conversions of the books.

[comparison/mmk-ye-2011-vs-other-texts.md](comparison/mmk-ye-2011-vs-other-texts.md) compares Ye's *Mūlamadhyamakakārikā* verse by verse with the GRETIL, DSBC and BDRC texts.

## Markdown layout

The files are written to be read as they stand, in the same way in every MEOBTIS source repository:

- A title, headings for chapters and sections, one paragraph per line, and one verse line per line with a blank line
  between stanzas.
- Section and verse numbers are kept. Line numbers, printed page numbers and manuscript folio numbers are left out;
  cite from the printed edition or the source.
- Words divided at a line end are joined.
- Ordinary Markdown: signs in the text that Markdown would read as markup are escaped with a backslash.

## Conversion

    python3 scripts/format_texts.py

It needs Python 3 and no other package; `scripts/readable.py` holds the rules shared by the MEOBTIS source
repositories and `scripts/layout.py` the steps shared by this script and its siblings. The script converts the files that are still in the as-printed layout (front matter `plain: true`) and
leaves the others as they are, so a second run changes nothing. Verse keeps its lines; the manuscript folio and line
references, and the line-break sign ▾ of the *Yuktiṣaṣṭikāvṛtti* fragments, are removed. The comparison in
`comparison/` is not touched. Corrections found by checking the files against the books are kept in `data/corrections.tsv` and applied during the
conversion. To run it again after changing a rule or the table, restore the as-printed files first
(`git checkout acfb7f5 -- texts`).
