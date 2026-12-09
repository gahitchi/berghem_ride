# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.source_probe import distribution, metadata_summary, VIEW, EXPECTED, HOST, PORTAL_FILENAME

class ProbeTests(unittest.TestCase):
    def test_blob(self):
        self.assertEqual(distribution(dict(id=VIEW,blobFilename=EXPECTED,blobId="abc-123")),HOST+"/api/assets/abc-123?download=true")
    def test_attachment(self):
        m={"id":VIEW,"metadata":{"attachments":[{"filename":EXPECTED,"assetId":"abc"}]}}
        self.assertIn("/api/views/"+VIEW+"/files/abc?",distribution(m))
    def test_identity(self):
        with self.assertRaises(ValueError): distribution(dict(id="other",blobFilename=EXPECTED,blobId="abc"))
    def test_unsafe(self):
        with self.assertRaises(ValueError): distribution(dict(id=VIEW,blobFilename=EXPECTED,blobId="../abc"))
    def test_missing(self):
        with self.assertRaises(ValueError): distribution(dict(id=VIEW,blobFilename="unrelated.zip",blobId="abc"))
    def test_ambiguous(self):
        m={"id":VIEW,"blobFilename":EXPECTED,"blobId":"abc","metadata":{"attachments":[{"filename":EXPECTED,"assetId":"xyz"}]}}
        with self.assertRaises(ValueError): distribution(m)
    def test_normalized_name(self):
        filename = EXPECTED.replace("_", " ").upper()
        self.assertEqual(distribution(dict(id=VIEW,blobFilename=filename,blobId="abc")),
                         HOST+"/api/assets/abc?download=true")
    def test_filename_path_rejected(self):
        with self.assertRaises(ValueError):
            distribution(dict(id=VIEW,blobFilename="../"+EXPECTED,blobId="abc"))
    def test_metadata_summary(self):
        meta={"id":VIEW,"blobFilename":"unexpected.zip","owner":{"email":"not included"},
              "metadata":{"attachments":[{"filename":"candidate.zip","blobId":"abc","extra":"ignored"}]}}
        result=metadata_summary(meta)
        self.assertEqual(result["blobFilename"],"unexpected.zip")
        self.assertNotIn("owner",result)
        self.assertEqual(result["attachments"],[{"filename":"candidate.zip","blobId":"abc"}])
    def test_live_portal_alias(self):
        meta={"id":VIEW,"displayType":"blob","viewType":"blobby",
              "blobFilename":PORTAL_FILENAME,"blobId":"b_example","blobFileSize":75028783,
              "blobMimeType":"application/zip; charset=binary"}
        self.assertEqual(distribution(meta),HOST+"/download/"+VIEW+"/application/zip")
    def test_alias_other_dataset_rejected(self):
        with self.assertRaises(ValueError):
            distribution(dict(id="other",blobFilename=PORTAL_FILENAME,blobId="abc"))
    def test_alias_ambiguous(self):
        m={"id":VIEW,"blobFilename":PORTAL_FILENAME,"blobId":"abc",
           "metadata":{"attachments":[{"filename":EXPECTED,"assetId":"xyz"}]}}
        with self.assertRaises(ValueError): distribution(m)
    def test_primary_wrong_mime(self):
        meta={"id":VIEW,"displayType":"blob","blobFilename":PORTAL_FILENAME,
              "blobId":"b_example","blobMimeType":"text/html"}
        with self.assertRaises(ValueError): distribution(meta)
