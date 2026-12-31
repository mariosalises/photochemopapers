#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Reader Module
# All the sources together
#


class Reader:
    def __init__(self, *readers):
        self.readers = readers

    def get_entries(self):
        return [entry for reader in self.readers for entry in reader.get_entries()]

    @property
    def working(self):
        """Publisher -> whether it has given any paper, new or not, in this run."""
        return {name: ok for reader in self.readers for name, ok in reader.working.items()}
