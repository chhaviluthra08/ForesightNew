import { notFound, redirect } from "next/navigation";

import { Container } from "@/components/layout/container";
import { UploadWorkspace } from "@/components/upload/upload-workspace";
import { createClient, getCurrentUser } from "@/lib/supabase/server";
import type { UploadedFileRecord } from "@/lib/uploads/types";

export default async function BusinessUploadPage({
  params,
}: {
  params: Promise<{ businessId: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { businessId } = await params;
  const supabase = await createClient();
  const { data: business } = await supabase
    .from("businesses")
    .select("id, name, currency")
    .eq("id", businessId)
    .eq("user_id", user.id)
    .maybeSingle();

  if (!business) notFound();

  const { data: initialUploads } = await supabase
    .from("uploaded_files")
    .select(
      "id, business_id, user_id, original_filename, file_format, mime_type, file_size_bytes, storage_bucket, storage_path, status, available_sheets, selected_sheet, detected_columns, column_mapping, data_quality_report, preview_rows, row_count, error_message, confirmed_at, created_at, updated_at",
    )
    .eq("business_id", business.id)
    .eq("user_id", user.id)
    .order("created_at", { ascending: false });

  return (
    <main>
      <Container className="py-12 sm:py-16">
        <UploadWorkspace
          businessId={business.id}
          businessName={business.name}
          currency={business.currency ?? "USD"}
          initialUploads={(initialUploads ?? []) as UploadedFileRecord[]}
        />
      </Container>
    </main>
  );
}
