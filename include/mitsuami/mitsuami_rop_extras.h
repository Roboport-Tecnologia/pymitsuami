/* The MIMI_ROP_extras extension to mitsuami's C API. Generated from the crate's
 * Rust source by mitsuami-ffi-gen: don't edit. */

#ifndef MITSUAMI_ROP_EXTRAS_H
#define MITSUAMI_ROP_EXTRAS_H

#include <mitsuami/mitsuami.h>

#if defined(__cplusplus)
extern "C" {
#endif

/** The extension: enable it by this name in `MimiInstanceCreateInfo`. */
#define MIMI_ROP_extras 1
#define MIMI_ROP_extras_SPEC_VERSION 1
#define MIMI_ROP_EXTRAS_EXTENSION_NAME "MIMI_ROP_extras"

#define MIMI_TYPE_TEXT_AREA_CREATE_INFO_ROP ((MimiStructureType)1000000001)
#define MIMI_TYPE_FIELD_WITH_ERROR_CREATE_INFO_ROP \
  ((MimiStructureType)1000000002)

/**
 * `MimiTextAreaCreateInfoROP`'s flags: none yet.
 */
typedef MimiFlags64 MimiTextAreaCreateFlagsROP;

/**
 * `MimiFieldWithErrorCreateInfoROP`'s flags: none yet.
 */
typedef MimiFlags64 MimiFieldWithErrorCreateFlagsROP;

typedef struct MimiTextAreaCreateInfoROP MimiTextAreaCreateInfoROP;
typedef struct MimiFieldWithErrorCreateInfoROP MimiFieldWithErrorCreateInfoROP;

/**
 * What `mimiCreateTextAreaROP` makes: a text area with a placeholder on
 * every platform, in a column it fills.
 */
struct MimiTextAreaCreateInfoROP {
  MimiStructureType type;
  const void* next;
  /**
   * Reserved: 0.
   */
  MimiTextAreaCreateFlagsROP flags;
  /**
   * The node the column is appended to as it's made; `MIMI_NULL_HANDLE`:
   * in no tree yet.
   */
  MimiNode parent;
  /**
   * Given back in the column's events.
   */
  void* userData;
  /**
   * Given back in the text area's events: `TEXT_CHANGED` as the user
   * types.
   */
  void* areaUserData;
  /**
   * What shows while it's empty; NULL: nothing.
   */
  const char* placeholder;
  /**
   * Its text to start with; NULL: none.
   */
  const char* value;
};

/**
 * What `mimiCreateFieldWithErrorROP` makes: a column holding a field (or
 * a row with it and its buttons) and, under it, the field's error.
 */
struct MimiFieldWithErrorCreateInfoROP {
  MimiStructureType type;
  const void* next;
  /**
   * Reserved: 0.
   */
  MimiFieldWithErrorCreateFlagsROP flags;
  /**
   * The node the column is appended to as it's made; `MIMI_NULL_HANDLE`:
   * in no tree yet.
   */
  MimiNode parent;
  /**
   * Given back in the column's events.
   */
  void* userData;
  /**
   * What goes in the column: the field, or a row with it. It moves
   * there from wherever it was.
   */
  MimiNode content;
  /**
   * The field the error marks, a text input, a password input or a text
   * area: `content` itself, or a node in it.
   */
  MimiNode field;
};

typedef MimiResult (*PFN_mimiCreateTextAreaROP)(
    MimiInstance instance, const MimiTextAreaCreateInfoROP* createInfo,
    MimiNode* column, MimiNode* area);
typedef MimiResult (*PFN_mimiSetTextAreaValueROP)(MimiNode column,
                                                  const char* value);
typedef MimiResult (*PFN_mimiSetTextAreaPlaceholderROP)(
    MimiNode column, const char* placeholder);
typedef MimiResult (*PFN_mimiCreateFieldWithErrorROP)(
    MimiInstance instance, const MimiFieldWithErrorCreateInfoROP* createInfo,
    MimiNode* column);
typedef MimiResult (*PFN_mimiSetFieldErrorROP)(MimiNode column,
                                               const char* error);

/**
 * Makes a text area with a placeholder on every platform, as
 * `TextAreaWithPlaceholder`: `*column`, sized and placed as any node,
 * holding `*area`, the platform's text area, which grows to fill it. Set
 * the text area's other properties (its accessible name, lines, read
 * only) on `*area`, and its text and placeholder with
 * `mimiSetTextAreaValueROP` and `mimiSetTextAreaPlaceholderROP`, so the
 * hint follows them.
 *
 * `createInfo` points to a valid `MimiTextAreaCreateInfoROP`; `column`
 * and `area` are valid for writes.
 */
static inline MimiResult mimiCreateTextAreaROP(
    MimiInstance instance, const MimiTextAreaCreateInfoROP* createInfo,
    MimiNode* column, MimiNode* area) {
  PFN_mimiVoidFunction mimiFound_ = 0;
  MimiResult mimiResult_;
  mimiResult_ =
      mimiGetInstanceProcAddr(instance, "mimiCreateTextAreaROP", &mimiFound_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  return ((PFN_mimiCreateTextAreaROP)mimiFound_)(instance, createInfo, column,
                                                 area);
}

/**
 * Sets a text area's text, which the user then edits: the hint shows
 * while it's empty. `column` is the one `mimiCreateTextAreaROP` made.
 *
 * `value` is null (no text) or a NUL-terminated string.
 */
static inline MimiResult mimiSetTextAreaValueROP(MimiNode column,
                                                 const char* value) {
  PFN_mimiVoidFunction mimiFound_ = 0;
  MimiResult mimiResult_;
  MimiInstance mimiInstance_ = MIMI_NULL_HANDLE;
  mimiResult_ = mimiGetNodeInstance(column, &mimiInstance_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  mimiResult_ = mimiGetInstanceProcAddr(mimiInstance_,
                                        "mimiSetTextAreaValueROP", &mimiFound_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  return ((PFN_mimiSetTextAreaValueROP)mimiFound_)(column, value);
}

/**
 * Sets a text area's placeholder, which the area holds on every
 * toolkit, as its `MIMI_TEXT_PROPERTY_PLACEHOLDER`, whether its own shows
 * it or the hint over it does.
 *
 * `placeholder` is null (none) or a NUL-terminated string.
 */
static inline MimiResult mimiSetTextAreaPlaceholderROP(
    MimiNode column, const char* placeholder) {
  PFN_mimiVoidFunction mimiFound_ = 0;
  MimiResult mimiResult_;
  MimiInstance mimiInstance_ = MIMI_NULL_HANDLE;
  mimiResult_ = mimiGetNodeInstance(column, &mimiInstance_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  mimiResult_ = mimiGetInstanceProcAddr(
      mimiInstance_, "mimiSetTextAreaPlaceholderROP", &mimiFound_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  return ((PFN_mimiSetTextAreaPlaceholderROP)mimiFound_)(column, placeholder);
}

/**
 * Makes a field with its error message under it, as `FieldWithError`:
 * `*column`, sized and placed as any node, holding `content` and the
 * message, shown while there's an error, which marks `field` too. Set it
 * with `mimiSetFieldErrorROP`.
 *
 * `createInfo` points to a valid `MimiFieldWithErrorCreateInfoROP`;
 * `column` is valid for a write.
 */
static inline MimiResult mimiCreateFieldWithErrorROP(
    MimiInstance instance, const MimiFieldWithErrorCreateInfoROP* createInfo,
    MimiNode* column) {
  PFN_mimiVoidFunction mimiFound_ = 0;
  MimiResult mimiResult_;
  mimiResult_ = mimiGetInstanceProcAddr(instance, "mimiCreateFieldWithErrorROP",
                                        &mimiFound_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  return ((PFN_mimiCreateFieldWithErrorROP)mimiFound_)(instance, createInfo,
                                                       column);
}

/**
 * Sets what's wrong with the field: shown under it, and marked on it,
 * where it reads back as the field's `MIMI_TEXT_PROPERTY_ERROR`; NULL or
 * empty: nothing.
 *
 * `error` is null or a NUL-terminated string.
 */
static inline MimiResult mimiSetFieldErrorROP(MimiNode column,
                                              const char* error) {
  PFN_mimiVoidFunction mimiFound_ = 0;
  MimiResult mimiResult_;
  MimiInstance mimiInstance_ = MIMI_NULL_HANDLE;
  mimiResult_ = mimiGetNodeInstance(column, &mimiInstance_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  mimiResult_ = mimiGetInstanceProcAddr(mimiInstance_, "mimiSetFieldErrorROP",
                                        &mimiFound_);
  if (MIMI_FAILED(mimiResult_)) return mimiResult_;
  return ((PFN_mimiSetFieldErrorROP)mimiFound_)(column, error);
}

#if defined(__cplusplus)
} /* extern "C" */
#endif

#endif /* MITSUAMI_ROP_EXTRAS_H */
