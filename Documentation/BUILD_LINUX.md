# Building SeaTraffic v3.5 on Linux

The accepted plugin runtime is v3.5; v3.5.1 was a distribution-only update. The current repository is maintained separately from the optional Python companion applications.

SeaTraffic v3.5 is a community-maintained continuation
of the original SeaTraffic plugin by Jonathan Harris
(Marginal).

Original project:
https://github.com/Marginal/SeaTraffic

Version 3.0 development contributor: kartingkid.

## 1. Supported environment

The plugin has been validated with:

- X-Plane 12
- Linux x86-64
- Debian 13
- AMD graphics
- Vulkan rendering

These describe the tested environment, not a compulsory
development workstation configuration.

Other Linux distributions may be suitable, provided
the necessary compiler, libraries and simulator
requirements are satisfied.

Windows, macOS and X-Plane 11 have not been validated
for this release.

## 2. Build dependencies

A C compiler, GNU Make, OpenGL development libraries
and GLU development libraries are required.

On Debian-based distributions:

    sudo apt install build-essential libgl-dev libglu1-mesa-dev

Equivalent packages may be used on other distributions.

The required X-Plane SDK files are supplied with the
source distribution under their original licence.

Python, Qt, Geany, SeaTraffic Studio and Little Xpconnect
are not required to compile the SeaTraffic plugin.

## 3. Source directory

Extract the SeaTraffic source archive into any
directory of your choice.

Open a terminal in the extracted SeaTraffic-Source
directory containing the Makefile.

No particular parent directory, username, IDE or
development environment is required.

## 4. Build the plugin

From the source directory:

    make

The compiled Linux plugin is produced at:

    build/lin.xpl

To perform a clean rebuild:

    make clean
    make

Note that make clean also removes any previously
generated plugin binary in SeaTraffic/64 within
the source tree.

Preserve any required binaries before cleaning.

## 5. Verify the compiled plugin

From the source directory:

    file build/lin.xpl
    readelf -dW build/lin.xpl
    sha256sum build/lin.xpl

The result should be a 64-bit Linux shared object.

The distributed v3.5 binary requires glibc 2.38
or later and libGL.so.1. Its direct shared library
dependencies also include libm.so.6 and libc.so.6.
These requirements were verified using readelf.
They do not guarantee compatibility with every
Linux distribution.

Locally compiled binaries may have different library
requirements depending on the build environment.

## 6. Optional debugging information removal

The default development build retains debugging
information.

To remove debugging information from a separate
distribution copy:

    cp build/lin.xpl build/lin-release.xpl
    strip --strip-debug build/lin-release.xpl

Keep the original debugging binary if required
for development or troubleshooting.

The v3.5 distribution binary has non-loaded debug
information removed. The v3.5 runtime has been built and reviewed
through functional testing in X-Plane 12.

## 7. Install the compiled plugin

Install the complete SeaTraffic runtime package
before replacing its plugin binary.

Close X-Plane.

Locate the SeaTraffic plugin directory within
your own X-Plane installation:

    Resources/plugins/SeaTraffic/64/

Back up the existing lin.xpl file.

Copy the newly compiled plugin into this directory
using the filename lin.xpl.

Do not replace the existing route databases,
vessel resources or configuration files unless
you intend to update them separately.

Start X-Plane and inspect Log.txt if the plugin
does not load correctly.

## 8. Development tools

Developers may use any suitable text editor, IDE,
compiler environment or version-control workflow.

SeaTraffic Studio is an optional standalone
configuration application and is distributed
separately.

The optional modified Little Xpconnect integration is distributed separately as [1.4.5-r1](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1), with binary, corresponding source and checksums. Kinds 1–14 are supported.

[SeaTraffic Studio](https://github.com/kartingkid/SeaTraffic-Studio) and [XP Ship Studio](https://github.com/kartingkid/XP-Ship-Studio) are independently maintained; neither is needed for the C build.

## 9. Licensing and attribution

Retain original copyright notices, contributor
credits and applicable licence notices.

See [LICENSE.md](../LICENSE.md), [LICENSING.md](../LICENSING.md), [ATTRIBUTION.md](../ATTRIBUTION.md) and the repository Licences directory.

The X-Plane SDK retains its original licence.

SeaTraffic development history is described in
[RELEASE_NOTES.md](../RELEASE_NOTES.md) and [DEVELOPMENT.md](DEVELOPMENT.md).

For timetable and seasonal configuration see the [independent Studio documentation](https://github.com/kartingkid/SeaTraffic-Studio/tree/main/docs). Historical feature changes are recorded in [RELEASE_NOTES.md](../RELEASE_NOTES.md).
