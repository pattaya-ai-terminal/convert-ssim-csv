try:
    import six

    cls = getattr(six, "_SixMetaPathImporter", None)
    if cls is not None and not hasattr(cls, "_path"):
        # PyInstaller + inspect can choke if this attribute is missing.
        cls._path = ""
except Exception:
    # Never fail startup because of this compatibility patch.
    pass
