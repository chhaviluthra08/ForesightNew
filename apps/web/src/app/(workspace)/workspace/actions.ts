"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { validateBusinessFormData } from "@/lib/business/validation";
import { createClient, getCurrentUser } from "@/lib/supabase/server";

export type BusinessFormState = {
  error?: string;
  fieldErrors?: Record<string, string>;
  saved?: boolean;
};

export async function createBusinessAction(
  _prevState: BusinessFormState,
  formData: FormData,
): Promise<BusinessFormState> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const parsed = validateBusinessFormData(formData);
  if (!parsed.ok) {
    return { error: parsed.message, fieldErrors: parsed.fieldErrors };
  }

  const supabase = await createClient();
  const { data, error } = await supabase
    .from("businesses")
    .insert({
      user_id: user.id,
      ...parsed.data,
    })
    .select("id")
    .single();

  if (error || !data) {
    return {
      error:
        error?.message ??
        "Could not create the business profile. Check your Supabase connection.",
    };
  }

  revalidatePath("/workspace");
  redirect(`/workspace/${data.id}`);
}

export async function updateBusinessAction(
  businessId: string,
  _prevState: BusinessFormState,
  formData: FormData,
): Promise<BusinessFormState> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const parsed = validateBusinessFormData(formData);
  if (!parsed.ok) {
    return { error: parsed.message, fieldErrors: parsed.fieldErrors };
  }

  const supabase = await createClient();
  const { error } = await supabase
    .from("businesses")
    .update(parsed.data)
    .eq("id", businessId)
    .eq("user_id", user.id);

  if (error) {
    return { error: error.message };
  }

  revalidatePath("/workspace");
  revalidatePath(`/workspace/${businessId}`);
  revalidatePath(`/workspace/${businessId}/settings`);
  return { saved: true };
}

export async function deleteBusinessAction(businessId: string): Promise<void> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const supabase = await createClient();
  const { error } = await supabase
    .from("businesses")
    .delete()
    .eq("id", businessId)
    .eq("user_id", user.id);

  if (error) {
    throw new Error(error.message);
  }

  revalidatePath("/workspace");
  redirect("/workspace");
}
