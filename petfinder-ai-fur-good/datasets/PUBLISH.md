# Publishing the two Kaggle datasets (owner only)

Both folders are ready and validated locally. Nothing has been published.

## Before you run anything

- **Publishing is irreversible in practice.** A public Kaggle dataset can be made private or deleted later, but the
  slug (`ajuarez93/<slug>`) stays taken, the URL may already be indexed and anyone may have downloaded a copy. Read both
  `README.md` files once more before the first command.
- **Licence decision for `rescue-trust-scenarios`:** 50 of the 60 descriptions in `scenarios.json` are verbatim
  adoption texts from the PetFinder.my Adoption Prediction competition data. The folder ships them under CC BY 4.0 with
  credit. If you prefer not to redistribute those texts, delete the `description` field from `scenarios.json` before
  publishing (the CSV and the notebook do not need it) and remove the "real descriptions" sentence from the README.
- `dataset-metadata.json` of each folder carries title, id, licence (CC-BY-4.0), keywords and file descriptions.
  If Kaggle rejects a keyword, remove it from the `keywords` list and run again.
- The CLI reads `~/.kaggle/kaggle.json`; the account must be `ajuarez93` (the ids start with that handle).

## Commands

Run from the repository root, one dataset at a time, and check the result page before the next one.

```bash
cd /Volumes/PortableSSD/dev/kaggle/petfinder-ai-fur-good

# 1. Price reference (30 procedures, 5 sources)
~/Library/Python/3.9/bin/kaggle datasets create -p datasets/my-vet-prices --public --dir-mode skip
~/Library/Python/3.9/bin/kaggle datasets status ajuarez93/malaysian-vet-procedure-prices-2026

# 2. Trust scenarios (60 synthetic cases)
~/Library/Python/3.9/bin/kaggle datasets create -p datasets/rescue-trust-scenarios --public --dir-mode skip
~/Library/Python/3.9/bin/kaggle datasets status ajuarez93/rescue-appeal-trust-scenarios-synthetic
```

`--dir-mode skip` uploads only the files in the folder, no subfolders. Leave out `--public` to create them private
first and flip them to public from the web page after reviewing the rendered README.

## After publishing

- Open each dataset page, check that the README renders and that the example notebook can be opened with
  "New Notebook" on the dataset (the notebooks resolve `/kaggle/input/<slug>` by themselves).
- Later changes go through `kaggle datasets version -p <dir> -m "<message>"`, never `create` again.
- Record the two URLs in Orquestra task AJU-93.
