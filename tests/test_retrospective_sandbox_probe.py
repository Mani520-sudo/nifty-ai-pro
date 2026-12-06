import json
import unittest
from pathlib import Path
from unittest.mock import patch
from retrospective_sandbox_probe import _argv,_validate,run_probe,CHECKS,NAMESPACES


class SandboxProbeTests(unittest.TestCase):
    def test_fixed_command(self):
        args=_argv(Path('/tmp/generated'),Path('/tmp/hidden'),tuple('ns' for _ in NAMESPACES),1000,[('/lib','usr/lib'),('/lib64','usr/lib64')])
        for n in ('user','pid','net','ipc','uts'):
            self.assertIn('--unshare-'+n,args)
        for flag in ('--disable-userns','--die-with-parent','--clearenv','--remount-ro'):
            self.assertIn(flag,args)
        self.assertNotIn('--bind',args)
        self.assertNotIn('--share-net',args)
        self.assertNotIn('--unshare-user-try',args)
        self.assertNotIn('/var/lib/nifty-evaluator',args)
        self.assertNotIn('/home',args)
        self.assertNotIn('/tmp/hidden',[args[i+1] for i,x in enumerate(args) if x=='--ro-bind'])
    def test_unknown_runtime_layout(self):
        with self.assertRaises(ValueError): _argv('/tmp/generated','/tmp/hidden',('ns',)*6,1000,[('/home',None)])
    def test_report_exact(self):
        d={k:True for k in CHECKS}
        self.assertEqual(_validate(json.dumps(d).encode()),d)
        for v in (False,1,None):
            d[CHECKS[0]]=v
            with self.assertRaises(ValueError): _validate(json.dumps(d).encode())
        with self.assertRaises(ValueError): _validate(b'x'*4097)
        with self.assertRaises(ValueError): _validate(json.dumps({k:True for k in CHECKS}).encode()[:-1]+b',"limits":true}')
    def test_root_refused(self):
        with patch('retrospective_sandbox_probe.os.geteuid',return_value=0),patch('retrospective_sandbox_probe.subprocess.run',side_effect=AssertionError('launched')):
            self.assertEqual(run_probe()['reason'],'RUN_AS_NORMAL_PERSONAL_USER')
    def test_missing_bwrap_refused(self):
        with patch('retrospective_sandbox_probe.os.geteuid',return_value=1000),patch('retrospective_sandbox_probe.os.getuid',return_value=1000),patch('retrospective_sandbox_probe.os.path.isfile',return_value=False),patch('retrospective_sandbox_probe.subprocess.run',side_effect=AssertionError('launched')):
            self.assertEqual(run_probe()['reason'],'BUBBLEWRAP_UNAVAILABLE')


if __name__=='__main__': unittest.main()
