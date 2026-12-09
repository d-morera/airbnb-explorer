"""Read generic passwords as raw CFData from macOS Keychain Services."""

from ctypes import CDLL, POINTER, byref, c_char_p, c_int32, c_long, c_uint32, c_void_p, string_at


_UTF8 = 0x08000100
_ITEM_NOT_FOUND = -25300


def _function(library, name, return_type, *argument_types):
    function = getattr(library, name)
    function.restype = return_type
    function.argtypes = argument_types
    return function


def read_generic_password(service: str, account: str) -> bytes | None:
    """Return exact bytes, or None when no entry matches service and account."""
    security = CDLL("/System/Library/Frameworks/Security.framework/Security")
    foundation = CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    create_string = _function(foundation, "CFStringCreateWithCString", c_void_p,
                              c_void_p, c_char_p, c_uint32)
    create_dictionary = _function(foundation, "CFDictionaryCreate", c_void_p, c_void_p,
                                  POINTER(c_void_p), POINTER(c_void_p), c_long, c_void_p, c_void_p)
    release = _function(foundation, "CFRelease", None, c_void_p)
    copy_matching = _function(security, "SecItemCopyMatching", c_int32, c_void_p, POINTER(c_void_p))
    data_length = _function(foundation, "CFDataGetLength", c_long, c_void_p)
    data_pointer = _function(foundation, "CFDataGetBytePtr", c_void_p, c_void_p)

    service_item = account_item = query = None
    data = c_void_p()
    try:
        service_item = create_string(None, service.encode("utf-8"), _UTF8)
        account_item = create_string(None, account.encode("utf-8"), _UTF8)
        if not service_item or not account_item:
            raise OSError("No se pudo preparar la búsqueda del Llavero.")
        keys = (c_void_p * 4)(*[
            c_void_p.in_dll(security, name).value
            for name in ("kSecClass", "kSecAttrService", "kSecAttrAccount", "kSecReturnData")
        ])
        values = (c_void_p * 4)(
            c_void_p.in_dll(security, "kSecClassGenericPassword").value,
            service_item,
            account_item,
            c_void_p.in_dll(foundation, "kCFBooleanTrue").value,
        )
        # The query borrows these references until SecItemCopyMatching returns.
        query = create_dictionary(None, keys, values, len(keys), None, None)
        if not query:
            raise OSError("No se pudo preparar la búsqueda del Llavero.")
        status = copy_matching(query, byref(data))
        if status == _ITEM_NOT_FOUND:
            return None
        if status or not data.value:
            raise OSError(status, "No se pudo acceder al Llavero.")
        length = data_length(data.value)
        return string_at(data_pointer(data.value), length) if length else b""
    finally:
        for reference in (data.value, query, account_item, service_item):
            if reference:
                release(reference)
