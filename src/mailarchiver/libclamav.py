# Copyright (C) 2026 Simson L. Garfinkel. All Rights Reserved.

"""Small ctypes binding to the public libclamav 1.x C ABI, hosted off the UI process.

Purpose: Wrap the public native ClamAV ABI for isolated scan workers.

How it works:
Load the selected library, own compiled engines and return typed verdicts for supplied bytes.

Fundamental dependents:

- ``scanner``: run-owned workers depend on these native engine operations.
- ``clamav_update``: candidate definition validation ultimately uses this engine boundary.
"""
from __future__ import annotations

import ctypes as c
import os
from functools import lru_cache
from pathlib import Path

from .clamav_definitions import DefinitionSet, certificates_path
from .processing.contracts import ScanEvidence, ScanStatus


CL_DB_PHISHING = 0x2
CL_DB_BYTECODE = 0x2000
CL_DB_OFFICIAL_ONLY = 0x1000
CL_ENGINE_CVDCERTSDIR = 37
CL_SCAN_GENERAL_HEURISTICS = 0x4
CL_SCAN_HEURISTIC_INCOMPLETE = 0xC4


def load_library(library: Path) -> c.CDLL:
    """Distinguish a missing engine from a present binary rejected by the native loader."""
    if not library.is_file():
        raise FileNotFoundError(f"ClamAV library is missing or not a file: {library}")
    try:
        return c.CDLL(str(library))
    except OSError as error:
        cause = error
        while cause.__cause__ is not None:
            cause = cause.__cause__
        raise OSError(f"ClamAV library is present ({library.stat().st_size} bytes) but cannot be loaded: "
                      f"{library}: {cause}") from error


@lru_cache(maxsize=4)
def engine_version(library: Path) -> str:
    if os.name == "nt":
        from .windows_scanner import probe_version
        return probe_version(library)
    native = load_library(library)
    native.cl_retver.restype = c.c_char_p
    return native.cl_retver().decode("ascii")


class ScanOptions(c.Structure):
    """clamav.h 1.x cl_scan_options (five uint32_t bitfields)."""
    _fields_ = [(name, c.c_uint32) for name in ("general", "parse", "heuristic", "mail", "dev")]


class Engine:
    """Own one compiled engine; never turn a native error into a clean verdict."""

    def __init__(self, library: Path, definitions: DefinitionSet, temporary_directory: Path) -> None:
        self.lib = load_library(library)
        self.definitions = definitions
        self.engine = None
        self.lib.cl_retver.restype = c.c_char_p
        self.version: str = self.lib.cl_retver().decode("ascii")
        if self.version.split(".")[0] != "1":
            raise RuntimeError(f"Unsupported libclamav ABI: {self.version}; expected 1.x")
        self.lib.cl_init.argtypes = [c.c_uint]
        self.lib.cl_strerror.argtypes = [c.c_int]
        self.lib.cl_strerror.restype = c.c_char_p
        self.lib.cl_engine_new.restype = c.c_void_p
        self.lib.cl_engine_free.argtypes = [c.c_void_p]
        self.lib.cl_engine_compile.argtypes = [c.c_void_p]
        self.lib.cl_load.argtypes = [c.c_char_p, c.c_void_p, c.POINTER(c.c_uint), c.c_uint]
        self.lib.cl_scanfile.argtypes = [c.c_char_p, c.POINTER(c.c_char_p), c.POINTER(c.c_ulong), c.c_void_p, c.POINTER(ScanOptions)]
        self._check(self.lib.cl_init(0))
        self.engine = self.lib.cl_engine_new()
        if not self.engine:
            raise RuntimeError("libclamav could not allocate an engine")
        try:
            self.lib.cl_engine_set_str.argtypes = [c.c_void_p, c.c_int, c.c_char_p]
            self._check(self.lib.cl_engine_set_str(self.engine, 13, os.fsencode(temporary_directory)))
            if certs := certificates_path():
                self._check(self.lib.cl_engine_set_str(self.engine, CL_ENGINE_CVDCERTSDIR, os.fsencode(certs)))
            signatures = c.c_uint(0)
            for definition in definitions.files:
                # Keep signature and bytecode scanning; omit CL_DB_PHISHING_URLS
                # so legitimate redirect links do not trigger URL-phishing heuristics.
                self._check(self.lib.cl_load(os.fsencode(definition.path), self.engine, c.byref(signatures),
                    CL_DB_PHISHING | CL_DB_BYTECODE | CL_DB_OFFICIAL_ONLY))
            if not signatures.value:
                raise RuntimeError("ClamAV loaded no signatures")
            self._check(self.lib.cl_engine_compile(self.engine))
        except BaseException:
            self.close()
            raise

    def _check(self, result: int) -> None:
        if result:
            raise RuntimeError(self.lib.cl_strerror(result).decode("utf-8", "replace"))

    def scan(self, path: Path) -> ScanEvidence:
        name = c.c_char_p()
        # All parsers; encrypted and over-limit inputs must not be reported clean.
        options = ScanOptions(CL_SCAN_GENERAL_HEURISTICS, 0xFFFFFFFF, CL_SCAN_HEURISTIC_INCOMPLETE, 0, 0)
        result = self.lib.cl_scanfile(os.fsencode(path), c.byref(name), None, self.engine, c.byref(options))
        return self._verdict(result, name)

    def scan_sample(self, sample: bytes) -> ScanEvidence:
        """Scan a bounded validation sample without competing with host file scanners."""
        if not sample or len(sample) > 65536:
            raise ValueError("Validation samples must contain 1–65536 bytes")
        self.lib.cl_fmap_open_memory.argtypes = [c.c_void_p, c.c_size_t]
        self.lib.cl_fmap_open_memory.restype = c.c_void_p
        self.lib.cl_fmap_close.argtypes = [c.c_void_p]
        self.lib.cl_scanmap_callback.argtypes = [c.c_void_p, c.c_char_p, c.POINTER(c.c_char_p),
            c.POINTER(c.c_ulong), c.c_void_p, c.POINTER(ScanOptions), c.c_void_p]
        buffer = c.create_string_buffer(sample)
        mapping = self.lib.cl_fmap_open_memory(buffer, len(sample))
        if not mapping:
            raise RuntimeError("ClamAV could not map the validation sample")
        try:
            name = c.c_char_p()
            options = ScanOptions(CL_SCAN_GENERAL_HEURISTICS, 0xFFFFFFFF, CL_SCAN_HEURISTIC_INCOMPLETE, 0, 0)
            result = self.lib.cl_scanmap_callback(mapping, b"validation-sample", c.byref(name),
                                                  None, self.engine, c.byref(options), None)
            return self._verdict(result, name)
        finally:
            self.lib.cl_fmap_close(mapping)

    def _verdict(self, result: int, name: c.c_char_p) -> ScanEvidence:
        detail = name.value.decode("utf-8", "replace") if name.value else self.lib.cl_strerror(result).decode("utf-8", "replace")
        status: ScanStatus = "clean" if result == 0 else "infected" if result == 1 else "scanner-error"
        if result == 1 and detail.startswith(("Heuristics.Limits.Exceeded", "Heuristics.Encrypted")):
            status = "unscannable"
        return ScanEvidence(status=status, detail=detail, engine_version=self.version, signature_version=self.definitions.versions)

    def close(self) -> None:
        if self.engine:
            self.lib.cl_engine_free(self.engine)
            self.engine = None
