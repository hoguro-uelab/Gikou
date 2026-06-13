# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Gikou (技巧) is a USI (Universal Shogi Interface) shogi engine written in C++11. It communicates with shogi GUI frontends (将棋所, ShogiGUI) via the USI protocol over stdin/stdout. The engine uses an alpha-beta search derived from Stockfish 7, with a learned evaluation function that combines KP/PP/controls/king-safety/slider features.

## Build Commands

```bash
# Mac/Linux release build (optimized, -O3 -DNDEBUG)
make release

# Windows release build (static, strips CLI commands via -DMINIMUM)
make gikou

# Development/debug build (-O2 -g3)
make development

# Unit tests (requires Google Test in lib/gtest-1.7.0/)
make test

# Profile build
make profile

# Distributed parallel search master (-DCLUSTER)
make cluster

# Consultation algorithm master (-DCONSULTATION)
make consultation

# Remove object files
make clean
```

All build artifacts land in `bin/` (executables) and `obj/` (object files).

## Learning / Training Commands

Run via the `release` or `development` binary with command-line flags (handled by `Cli::ExecuteCommand` in `cli.cc`). Steps must be run in order:

```bash
./bin/release --learn-progress         # Step 1: learn game-phase weights
./bin/release --learn                  # Step 2: learn evaluation parameters
./bin/release --learn-probability      # Step 3: learn move probabilities
./bin/release --create-book            # Step 4: build opening book database

# Reinforcement learning (RootStrap)
./bin/release --generate-positions
./bin/release --learn-with-rootstrap

# RootStrap + logistic regression combined
./bin/release --generate-positions
./bin/release --generate-games
./bin/release --learn-with-regression
```

Input: `kifu_db.txt` (UTF-8 kifu database, filename must be exactly `kifu.txt` in the working directory per the README; the repo currently has `kifu_db.txt`).

## Architecture

### Entry Point & Startup
`main.cc` initializes all static tables in a fixed order (Square → Bitboard → ExtendedBoard → Zobrist → HuffmanCode → Mate1Ply → Search → PsqPair → Progress → Evaluation → Material → MoveProbability), then dispatches to `Usi::Start()` (no args) or `Cli::ExecuteCommand()` (with args). The `CLUSTER` and `CONSULTATION` compile-time flags redirect to alternative main loops.

### Board Representation
- **`Position`** (`position.h/cc`) — complete board state: piece placement, hands, side to move, Zobrist hash, move history.
- **`Bitboard`** (`bitboard.h/cc`) — 9×9 shogi bitboard using SSE 4.2 SIMD intrinsics.
- **`ExtendedBoard`** (`extended_board.h/cc`) — augments Position with per-square control counts (attack counts for each side), used by evaluation.

### Search
**`Search`** (`search.h/cc`) — alpha-beta search with iterative deepening, null-move pruning, LMR, and killer/history heuristics; derived from Stockfish 7. Supports up to 64 threads (`kMaxSearchThreads`). Thread coordination is managed by `ThreadManager` (in `thread.h/cc`) via `SharedData` (`shared_data.h`). The `Thinking` class (`thinking.h/cc`) is the top-level interface that sets up the search and manages the USI `go` command lifecycle.

### Evaluation
**`Evaluation`** (`evaluation.h/cc`) — evaluates a position using a feature-weight model stored in the global `g_eval_params` (`EvalParameters`).

Evaluation is split into categories tracked in `EvalDetail`:
- **KP** (King-Piece): king position × each other piece's PSQ index, for both kings.
- **PP** (Piece-Piece): all pairs of non-king pieces' PSQ indices.
- **Controls**: per-square attack counts relative to each king.
- **King safety**: 8-neighborhood around each king, weighted by attacker hand pieces.
- **Sliders**: rook/bishop/lance attack reach relative to each king.

All weights are stored as `PackedScore` (`Pack<int32_t, 4>`), where the 4 slots hold opening / middle-game (or tempo) / end-game / progress-weight simultaneously, allowing SIMD-parallel computation across game phases. The scale is `kFvScale = 1 << 16` (fixed-point; divide by this to get centipawn values).


`Evaluation::EvaluateDifference()` does incremental updates rather than full recomputation.

### Learning
**`Learning`** (`learning.h/cc`) — gradient-based learning of `EvalParameters`. Uses `ExtendedParams` (a float mirror of `EvalParameters` with dimension reduction applied) and `Gradient`. Supports RootStrap and logistic regression (激指 method). The `PackedWeight` type (`Pack<float, 4>`) parallels `PackedScore` for training.

### USI Protocol
**`Usi`** / **`UsiProtocol`** (`usi.h/cc`, `usi_protocol.h/cc`) — parse/respond to USI commands (`usi`, `isready`, `position`, `go`, `stop`, `quit`, etc.). Options (threads, hash size, book file, depth limit, etc.) are stored in `UsiOptions`.

### Move Generation & Ordering
- **`Movegen`** (`movegen.h/cc`) — generates legal/pseudo-legal moves.
- **`Movepick`** (`movepick.h/cc`) — staged move picker (hash move → captures by SEE → killers → quiets).
- **`Swap`** (`swap.h/cc`) — Static Exchange Evaluation (SEE).
- **`MoveFeature`** / **`MoveProbability`** (`move_feature.h/cc`, `move_probability.h/cc`) — logistic regression model for move ordering probability.

### Other Components
- **`Progress`** (`progress.h/cc`) — game phase scalar [0, 1] (opening→endgame), loaded from `progress.bin`.
- **`Book`** (`book.h/cc`) — binary opening book.
- **`Mate1Ply`** / **`Mate3`** — forced checkmate solvers.
- **`Cluster`** / **`Consultation`** — loosely-coupled parallel search and consultation algorithm (compile-time enabled).
- **`GameDb`** / **`TeacherData`** — kifu database parsing and teacher position generation for learning.

## Coding Style

Follows [Google C++ Style Guide](https://google.github.io/styleguide/cppguide.html). Doxygen comments on public APIs (in Japanese). Compile-time dispatch via templates and `constexpr`; runtime polymorphism avoided for performance.
