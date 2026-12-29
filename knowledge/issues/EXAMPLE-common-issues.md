# Common issues (example, adapt to your company)

## Printer does not print or document stuck in the queue

### Symptoms
- "I sent it to print and nothing came out", "printer offline", "stuck in the queue"
- document with the status "Error" or "Printing" that never leaves the queue

### Cause
Print spooler stuck, printer off or without network, or the printer IP has changed.

### Solution
1. Check that the printer is on and shows no error (paper, toner, open door).
2. Ping the printer IP (see the IP spreadsheet).
3. No response: check the network cable and compare the IP on the printer panel with the spreadsheet.
4. It responds: clear the queue. On the user's PC, in a Command Prompt as administrator, run
   `net stop spooler`, delete the files in `C:\Windows\System32\spool\PRINTERS` and run `net start spooler`.
5. Print again. If it still fails, remove the printer and add it again by IP.

### Escalate
Hardware error on the panel (fuser, recurring paper jam): call the printer service provider.

## Computer without internet or network

### Symptoms
- "the internet is down", "no website opens", globe icon with an X
- only one PC without network, the others working

### Cause
Loose cable, duplicate or wrong IP, disabled network card, or a problem in the switch or wall port.

### Solution
1. Ask whether it is only this PC or the whole department. A whole department points to the network.
2. Ping the PC. If it does not respond, check the cable and the network card light.
3. On the PC, run `ipconfig`. An IP starting with 169.254 means no DHCP: run `ipconfig /release` and `ipconfig /renew`.
4. With an IP but no browsing: `ping 8.8.8.8` (internet) and `nslookup google.com` (DNS).
5. "IP address conflict": check in the spreadsheet who else uses that IP.

### Escalate
Whole department offline: check the rack switch. Whole company: internet provider.

## Network folder does not open or mapped drive disappeared

### Symptoms
- "drive Z: is gone", "the department folder does not open", "network path was not found"
- "Access denied" when opening the folder

### Cause
PC outside the network or VPN, file server down, expired user account or missing permission.

### Solution
1. Ping the file server. If it does not respond, the problem is in the server or the network.
2. Try the direct path (`\\SERVER\Folder`) in Run (Win+R).
3. "Access denied": check the user's AD groups. After a group change, the user must sign out and in again.
4. Drive missing: map it again, or run `gpupdate /force` and sign in again.

### Escalate
File server down: high priority, it affects everyone.

## Slow computer

### Symptoms
- "the PC is very slow", "everything takes long to open", "it keeps freezing"

### Cause
Full disk, little memory, too many startup programs or a failing hard disk.

### Solution
1. Check memory, free disk space and system in OCS.
2. Drive C: with less than 10% free: run Disk Cleanup and remove temporary files.
3. Task Manager > Startup apps: disable what is not needed.
4. 4 GB of memory or less with Windows 10 or 11: candidate for a memory upgrade.
5. Old mechanical disk: replacing it with an SSD usually solves it.

### Escalate
Noise or disk errors: back up the user's data before anything else.
