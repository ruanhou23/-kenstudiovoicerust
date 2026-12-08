import { useTranslation } from 'react-i18next';
import { getBridge } from '@/components/bridge';
import { ExternalLink } from '@/components/external-link';
import { brandIcon } from '@/lib/brand';
import { ModelCredits } from './model-credits';
import { SettingsRow, SettingsSection } from './settings-layout';

export function AboutSettings() {
  const { t } = useTranslation();
  const bridge = getBridge();
  return (
    <>
      <SettingsSection title={t('about.title')}>
        <SettingsRow id="about-app" title={t('about.app')}>
          <span className="inline-flex items-center gap-2 text-sm font-medium" translate="no">
            <img src={brandIcon} alt="" className="size-5" />
            kenstudiovoicerust
          </span>
        </SettingsRow>
        <SettingsRow id="about-version" title={t('about.version')}>
          <span className="font-mono text-xs">
            {bridge?.app.version ?? __APP_VERSION__} ({__BUILD_COMMIT__})
          </span>
        </SettingsRow>
        <SettingsRow id="about-copyright" title={t('about.copyright_label')}>
          <span className="text-xs" translate="no">
            © 2026 Ken (ruanhou23)
          </span>
        </SettingsRow>
        <SettingsRow id="about-license" title={t('about.license_label')}>
          <span className="inline-flex items-center gap-3 font-mono text-xs">
            <ExternalLink href="https://github.com/ruanhou23/-kenstudiovoicerust/blob/main/LICENSE">
              AGPL-3.0-only
            </ExternalLink>
            <ExternalLink href="https://github.com/ruanhou23/-kenstudiovoicerust/blob/main/COPYRIGHT">
              COPYRIGHT
            </ExternalLink>
          </span>
        </SettingsRow>
      </SettingsSection>
      <ModelCredits />
    </>
  );
}
