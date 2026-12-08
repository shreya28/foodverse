import { ExperienceDetail } from "@/components/experiences/experience-detail";

export default async function ExperiencePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ExperienceDetail slug={slug} />;
}
