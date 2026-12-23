# 18.0.2.7.71 · Ribbon artwork

The main ribbons folder supplied 29 replacement PNGs. The other 84 ribbon files still contain sample artwork. Medal and attachment files are unchanged. The Kanban preview centres the artwork in a 120 × 120 area and keeps the original proportions. Dual-type cards still show the medal first.

Upgrade ribbon_medal and refresh the browser. To reload the files manually, use **Ribbon Medal → Configuration → Reload Module Images**. Existing manual uploads are protected. For saved rack combinations, open the affected decoration and click **Update Rack Images**.

| Updated decoration | File |
| --- | --- |
| Seniority1 | ribbons/jesthata_1.png |
| seniority2 | ribbons/jesthata_2.png |
| Seniority3 | ribbons/jesthata_3.png |
| Election1991 | ribbons/1991_election.png |
| Election2001 | ribbons/2001_election.png |
| Election1996 | ribbons/1996_election.png |
| BPM (sheba) | ribbons/bpm_sheba.png |
| BPM | ribbons/bpm.png |
| PPM (Sheba) | ribbons/ppm_sheba.png |
| IG Badge A | ribbons/ig-a.png |
| IG Badge B | ribbons/ig-b.png |
| IG Badge C | ribbons/ig-c.png |
| IG Badge D | ribbons/ig-d.png |
| IG Badge E | ribbons/ig-e.png |
| IG Badge F | ribbons/ig-f.png |
| PPM | ribbons/ppm.png |
| Rajat Jayanti | ribbons/rajat_jayanti.png |
| Nirapotta | ribbons/nirapotta.png |
| sarada | ribbons/sarada.png |
| East Timore | ribbons/untaet.png |
| Plabon 1998 | ribbons/98_plabon.png |
| Cyclone 91 | ribbons/91_ghurnijhar.png |
| PSC | ribbons/police_staff_college.png |
| Golden Jubilee | ribbons/50_years_of_east_bengal.png |
| 200 Years Of BGB | ribbons/200_years_of_bgb.png |
| Election2008 | ribbons/2008_election.png |
| Election2014 | ribbons/2014_election.png |
| Election2018 | ribbons/2018_election.png |
| Election2024 | ribbons/2024_election.png |

# Replace the sample artwork

These numbered samples are placeholders. Their colours and symbols do not identify real awards. Replace them before issuing customer previews or publishing products.

1. Open index.csv in Excel and look up the exact award. PPM is sample 017. PPM (Sheba) is 010. Rajat Jayanti is 018.
2. Replace the PNG files under ribbon_medal/static/src/images/ on the Odoo server. Keep the same folder, spelling, case and extension. For PPM use ribbons/ppm.png and medals/ppm.png. Export a real PNG instead of renaming a JPEG. The CSV is a lookup guide. Editing it does not change the mapping.
3. Install or upgrade ribbon_medal once. For later PNG changes choose **Ribbon Medal → Configuration → Reload Module Images** as a Ribbon Medal manager. Check the result and reopen the product. Keep the same files on all servers.
4. Open the affected decoration and click **Update Rack Images** to rebuild previously saved rack combinations. The loader leaves generated rack variant artwork alone.
5. Keep your own copy of the artwork folder outside the module. Copy it back before upgrading to a later release. Back up both database and filestore for manually uploaded artwork.

| Folder | Recommended pixels | Use |
| --- | --- | --- |
| ribbons | 432 × 156 | Full ribbon, without device |
| medals | 240 × 640 | Full medal, transparent background |
| attachments | 432 × 156 | Centre the device on a transparent canvas for ribbon overlays |
| accessories | 512 × 384 | Catalog and material templates |
| defaults | Match the corresponding row above | Shared samples for custom records without a catalog mapping |

Use still PNG files up to 10 MB and at most 4096 pixels on either side. Different proportions may be cropped by the rack renderer. Odoo can resize uploaded files. Both Size S and L inherit the same template image unless the variant has its own image.

Empty template images are populated. Replacing a file updates templates that still use the last imported artwork. An existing manual upload is kept. To opt back into file management, back up that upload, remove the template image, save and reload. Missing or invalid source files are skipped and logged. Files in the static folder can be publicly accessible. Store only public product art here.
