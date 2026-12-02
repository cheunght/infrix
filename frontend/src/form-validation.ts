import type { FormInstance } from "element-plus";

/**
 * Validate an Element Plus form and scroll to the first invalid field on failure.
 */
export async function validateFormAndScroll(form: FormInstance | null | undefined): Promise<boolean> {
  if (!form) return false;
  try {
    await form.validate();
    return true;
  } catch (invalidFields) {
    if (invalidFields && typeof invalidFields === "object") {
      const firstKey = Object.keys(invalidFields)[0];
      if (firstKey) form.scrollToField(firstKey);
    }
    return false;
  }
}
