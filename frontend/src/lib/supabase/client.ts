
import {
  createClient,
  type SupabaseClient,
} from "@supabase/supabase-js";

let supabase: SupabaseClient | undefined;

export function createSupabaseBrowserClient(): SupabaseClient {
  if (supabase) {
    return supabase;
  }

  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!supabaseUrl || !supabaseAnonKey) {
    throw new Error(
      "Supabase environment variables are missing. " +
        "Check NEXT_PUBLIC_SUPABASE_URL and " +
        "NEXT_PUBLIC_SUPABASE_ANON_KEY in frontend/.env.local.",
    );
  }

  supabase = createClient(supabaseUrl, supabaseAnonKey);

  return supabase;
}
