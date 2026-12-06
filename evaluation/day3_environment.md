# Day 3 benchmark environment

- Application revision: `ccd4658`. The Day 2 evaluation package is in the local working tree.
- Windows, Intel Core i5-1235U, 7.68 GiB RAM.
- Python 3.13.3, Node.js v22.15.1, Ollama 0.40.21.
- Model: `qwen2.5:3b`, GGUF Q4_K_M, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`.
- The AI run processes 28 notes sequentially with temperature 0 and a 120-second adapter timeout. No explicit warm-up was performed. Initial cache state was not recorded.
- The scheduling run uses ten fixed scenarios, three ordering policies and 21 timing iterations per scenario–policy pair. The timing metric excludes output serialization and constraint validation.
