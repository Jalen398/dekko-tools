import sys

if sys.argv[1:] == ['--security-fixture-check']:
    from dekko_tools.security_fixture_check import run_check
    raise SystemExit(run_check())
elif sys.argv[1:] == ['--security-fixture-parent']:
    from dekko_tools.security_fixture_check import run_parent
    raise SystemExit(run_parent())
elif sys.argv[1:] == ['--recovery-fixture-check']:
    from dekko_tools.recovery_fixture_check import run_fixture_check
    raise SystemExit(run_fixture_check())
elif sys.argv[1:] == ['--messenger-fixture-check']:
    from dekko_tools.messenger_fixture_check import run_check
    raise SystemExit(run_check())
else:
    from dekko_tools.app import main
    raise SystemExit(main())
