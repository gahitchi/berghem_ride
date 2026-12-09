# SPDX-License-Identifier: GPL-3.0-only
import unittest
from geo.source_probe import distribution, VIEW, EXPECTED, HOST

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
