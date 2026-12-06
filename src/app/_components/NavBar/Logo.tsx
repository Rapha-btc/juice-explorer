import { Image } from '@chakra-ui/react';

import { ExplorerLink } from '../../../common/components/ExplorerLinks';

export function Logo(_props: { color?: string }) {
  return (
    <ExplorerLink href={'/'} title="Juice net Explorer">
      <Image
        src="/juice/juice-logo.svg"
        alt="Juice net Explorer"
        aria-label="Homepage"
        h={7}
        w={7}
        flexShrink={0}
      />
    </ExplorerLink>
  );
}
