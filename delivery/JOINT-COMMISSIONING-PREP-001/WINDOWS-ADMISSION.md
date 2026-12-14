# Exact Windows 004 admission — pending real donor

After the independently reviewed corrected POLYGLOT handoff and real 004 assembly, run on native Windows with existing Python 3.13.5 and the recorder's required .NET runtime. From this directory, materialize the exact witness from Git without Windows checkout newline conversion (choose a new external filename):

    py -3.13 -c "import subprocess; open('test_pyserial_loopback.exact.py','xb').write(subprocess.check_output(['git','cat-file','blob','12bc843a35b7b2c5b39eb080db982381cf431d4f']))"

Then run:

    py -3.13 -B admit004.py <004-HOLD.zip> <archive-SHA256> <manifest-SHA256> <file-count> "C:/joint 004 clean" "C:/joint 004 evidence" --pyserial-witness test_pyserial_loopback.exact.py

Use the exact reviewed assembly receipt for the three pins; both destination directories must be absent, with existing parents. Never derive admission pins from an unknown ZIP. This is the narrow successor to the successful 003 Windows gate, not a replacement for independent review.

The command checks the archive and manifest before extraction, checks all files, executes the unchanged native recorder offline self-check, requires its exact prior receipt (five packet cases, no hardware access, empty stderr), runs the packaged Speech receipt (at least 10 tests) and scripted CDC (at least 26 tests) suites, refuses zero/skipped/short suite outcomes, authenticates the exact external qualified witness and the extracted CDC controller/test sources, then runs the witness with existing PySerial 3.5 in an isolated interpreter against the extracted controller. It checks all four socket cases, timing, timeout restoration, command counts and no hardware access before verifying all extracted files again. The witness is copied to external evidence, not taken from the archive. Missing or mismatched witnesses fail closed. No dependency installation is performed by admission. Only success writes admission.json. Retain stdout/stderr, exact repository head and archive receipt together. Do not run on hardware, install dependencies, or claim physical operation. The frozen 003 evidence remains unchanged.

Local portable checks: python -B -m unittest -v test_admit004 (3 methods PASS, Python 3.13.5 Linux). Synthetic ZIP and receipt controls only; no native Windows execution or actual 004 archive in this commit. No workflow commissioned before qualified corrected donor.
