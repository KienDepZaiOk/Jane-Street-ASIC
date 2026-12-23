# ASIC milestone workflow

Apply this workflow after the initial programmable UART prototype milestone.

1. A milestone is complete only when its acceptance tests pass. Save a known-good checkpoint and record the tests, supported behavior, and routed CMOS5L area and timing when available.
2. Use measurements to identify the largest bottleneck. Try one focused improvement at a time, with at most two attempts per milestone. Treat FPGA measurements as evidence for the FPGA prototype only. Use the CMOS5L flow for ASIC area and timing.
3. Rerun the full regression suite and compare against the baseline under the same conditions. Keep an experiment only if it improves the stated metric, preserves supported behavior, and stays within the agreed timing and area budget. Otherwise discard only the experiment and preserve the user's edits.
4. Record the experiment, before and after results, what was kept, and the next milestone in `PROGRESS.md`. Continue to the next planned milestone without waiting for approval unless one of the boundaries below applies.

Ask the user before changing the pinout, loader interface, or architecture, or before pushing, publishing, or submitting. Stop if a change cannot be verified or the known-good baseline cannot be recovered.
