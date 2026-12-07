# R8 evaluator identity and linked runtime libraries — operator-reported

Evaluator identity: uid=997(nifty-evaluator), gid=986(nifty-evaluator), groups=986(nifty-evaluator). Exact configured identity matches. No unexpected supplementary groups reported.

The operator supplied both ldd outputs. Python resolved libm.so.6, libz.so.1, libexpat.so.1, libc.so.6 and ld-linux-x86-64.so.2. Bubblewrap resolved libselinux.so.1, libcap.so.2, libc.so.6, libpcre2-8.so.0 and ld-linux-x86-64.so.2. No missing library reported. linux-vdso.so.1 is a kernel-provided virtual object. Reported library paths are /lib/x86_64-linux-gnu and /lib64; resolved targets and individual package ownership/integrity remain to be checked. Do not treat ldd as full runtime dependency closure or independent trust proof. Previously supplied package integrity checks reported no discrepancies for seven named packages. Docker and Podman absent.

GitHub Actions disposable root-only generated fixture workflow run 47899787089 on verify/r8-root-fixtures, head 062fd22aa6401243be1709fbbff4124d7441a955, was observed queued. No PASS until actual logs and conclusion establish six executed passing tests. Separate from actual evaluator rehearsal.

R8 accepted disabled candidate remains frozen. No installation, activation, original data access, acquisition or fitting authorized. No premium model usage requested at this step.
