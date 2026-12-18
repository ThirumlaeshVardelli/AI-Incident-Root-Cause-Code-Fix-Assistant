# Interview guide

## A two-minute walkthrough

Start with the profile sample. The report says a missing user name raises AttributeError. The function is retrieved with its file and line span. The proposed change supplies an empty string before trimming. Open the baseline tab to show the exception, then show the same test passing in a new container. Point out that the edit also changes behavior for falsey values such as zero. Ask whether the contract should distinguish None from other invalid inputs. This is why a reviewer still matters.

## What makes this RAG?

Retrieval supplies evidence from a specific snapshot before generation. Python AST boundaries separate top-level functions, imports and classes. Long spans split into 60-line windows. Text and configuration files use windows. BM25 weights terms using their frequency and rarity. The local MiniLM encoder produces 384-dimensional vectors. Hybrid scoring fuses ranks and boosts exact symbols, filenames and trace lines. On the independent set, semantic-only retrieval performed best. Compare the measured ranks in evaluation/retrieval.json. The top five chunks become context. A large class can split across windows and an unrelated file can rank above the cause. Inspect evidence before trusting the explanation.

## Why use a graph?

Each stage has a separate responsibility. The conditional review edge makes retries explicit. In live mode a failed comparison can feed the previous diff and output into the next proposal. Three proposals is the hard limit. The runner and permission checks are server code outside the model. A tool-free prompt helps constrain behavior, but authorization belongs to the server. A crash can interrupt a job because only coarse database progress is durable.

## What is verified?

A failed baseline must identify at least one failing pytest test. The patched process must return zero and all previously observed test IDs must appear among passes. A missing previously passing test is reported as a regression. Timeout, syntax error or absent runner cannot establish success. Compiling Python catches syntax errors before pytest. The test report cannot establish business correctness or rule out tampering by hostile tests.

## How would you defend the metrics?

Precision at K divides relevant retrieved items by K. Recall divides them by all relevant items. With one target and K equal to one the two coincide. MRR averages reciprocal first-hit ranks with zero for misses. The six labels contain symbol names and small candidate pools. A stronger study would hold out repositories, remove symbol hints, add distractors and compare keyword, vector and hybrid results using the same labels. Measure end-to-end repair with independent hidden tests and record cost and latency per attempt.

## Scaling and security

One local worker avoids saturating the laptop. The current JSON records make snapshots easy to reproduce but duplicate source across attempts. At scale use immutable content hashes, a tenant-aware vector index, normalized run tables, a job queue with leases and an isolated pool of short-lived workers. Scope GitHub App tokens to the selected installation. Restrict provider egress, require code-owner approval and move execution onto dedicated disposable VMs. Never give a model direct shell or Docker access.
