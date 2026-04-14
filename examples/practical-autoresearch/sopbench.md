The full loop:

Autoresearch Loop
  └─ tunes Appleseed Flow Engine
      └─ which generates Bank SOP Flow
          └─ which runs against SOPBench
              └─ score feeds back to autoresearch

Each round: analyze failures → improve the engine → regenerate flow → re-evaluate. The bank score is the fitness function for the engine itself.

This is a proper self-improving system test. Working on it.