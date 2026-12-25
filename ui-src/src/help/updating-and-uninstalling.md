# Updating and uninstalling

The workspace never goes online by itself, so it does not know when there is a new version. You look when you want to.

## Update

1. Open **Help > Software update**. It shows the version you have.
2. Press **See the newest version on GitHub**. The list of versions opens in your web browser, newest first. If the top number is higher than yours, there is something new.
3. Save your placement and let any run finish: updating restarts the workspace.
4. Open PowerShell in the OpenPointStitcher folder and run `.\stitch.ps1 update` (on Linux, `./stitch.sh update`). It needs internet and takes several minutes.
5. Reload this page.

Your projects and scans are not touched. If the new version cannot be fetched or built, the one you have keeps running.

## Uninstall

With Docker Desktop running, open PowerShell in the OpenPointStitcher folder and run `.\uninstall.ps1` (on Linux, `./uninstall.sh`). It asks one question at a time, and pressing Enter always means no.

- **The container** goes when you answer `y`. Your projects and scans are ordinary folders, so they stay.
- **The images**, the built program, take several GB. Answer `y` to free the space.
- **Your project and scan files** are deleted only if you type `delete my files`. That is for good. Folders you keep somewhere else are never touched.
- **Docker Desktop** is uninstalled only if you type `remove docker`. Other programs may use it. On Linux the script never removes Docker.

The OpenPointStitcher folder itself stays, with anything you kept in it. Delete it yourself when you are sure.
