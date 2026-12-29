# SeaTraffic release management

SeaTraffic, SeaTraffic Studio and XP Ship Studio have independent master projects and GitHub repositories. Review and publish each project separately. Updating documentation or repository structure does not, by itself, change the accepted SeaTraffic program version.

## Normal maintenance

1. Develop and test in the authoritative local master.
2. Retain a verified backup of accepted source, binary and runtime resources. Keep personal installed simulator assets and configuration separate.
3. Review changes in Git Cola, stage only intended application, documentation and approved data files, and commit locally.
4. Test the intended distribution from the committed source. Verify runtime checksum and model/resource paths; run simulator acceptance for functional changes. Configuration-only documentation changes do not require a C rebuild.
5. Review licence notices, privacy and resource provenance. Push the accepted commit through Git Cola and verify the public repository.

## Versioned releases

For a new versioned distribution, preserve the accepted matching binary, source, applicable licence notices, build instructions and SHA-256 checksums. Test the complete runtime ZIP from a clean installation. Publish a new tag and release only after reviewing the actual assets, release notes and version decision. Verify the public downloads and retain an archive of the accepted distribution and evidence.

Existing tags and release assets are historical snapshots. Do not replace old archives simply to update their documentation. The current v3.5.1 release is the original distribution-only update; the current master branch has independent companion links and consolidated documentation.

Earlier combined publication builders produced bundled Studio and converter packages. Do not use such a builder for a new standalone distribution without reviewing and updating its scope. Use the independent project repositories for Studio and converter publication.

Little Xpconnect is maintained separately; follow the [connector setup and source guide](LITTLENAVMAP_SETUP.md) and the [independent connector release](https://github.com/kartingkid/SeaTraffic-XP12/releases/tag/connector-1.4.5-r1). Verify a newly built connector in an isolated trial and retain a rollback binary before replacing a known-good installation.

[SeaTraffic releases](https://github.com/kartingkid/SeaTraffic-XP12/releases) · [Studio](https://github.com/kartingkid/SeaTraffic-Studio) · [XP Ship Studio](https://github.com/kartingkid/XP-Ship-Studio)
