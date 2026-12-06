'use client';

import { Box, Flex } from '@chakra-ui/react';
import { FC } from 'react';

import { PAGE_MAX_WIDTH } from '../../common/constants/constants';
import { RELEASE_TAG_NAME } from '../../common/constants/env';
import { useGlobalContext } from '../../common/context/useGlobalContext';
import { buildUrl } from '../../common/utils/buildUrl';
import { Link, LinkProps } from '../../ui/Link';

const FooterLink: FC<LinkProps> = ({ children, href, target, rel }) => {
  return (
    <Link href={href} fontSize={'xs'} target={target} rel={rel}>
      {children}
    </Link>
  );
};

export const Footer: FC = () => {
  const network = useGlobalContext().activeNetwork;

  return (
    <Box
      mx="auto"
      width="100%"
      maxWidth={PAGE_MAX_WIDTH}
      mt={'auto'}
      mb={['16px', '16px', '32px']}
      px={['16px', '16px', '32px']}
    >
      <Flex direction={'column'} suppressHydrationWarning={true}>
        {/* {isHomePage && colorMode === 'light' && (
          <div
            id={'lightbox-inline-form-50d327d3-62d7-4896-a6d3-1363b5923751'}
            style={{ textAlign: 'center', backgroundColor: 'transparent' }}
          ></div>
        )} */}
        <Flex
          flexDirection={['column', 'column', 'row']}
          alignItems={['center', 'center', 'unset']}
          textAlign={['center', 'center', 'unset']}
          px={'unset'}
        >
          <Flex display="flex" flexDirection={'column'} gap="5px">
            <Flex pb={['8px', '8px', 'unset']} pr={['unset', 'unset', '16px']} gap={'16px'}>
              <FooterLink href={buildUrl('/transactions', network)}>Recent transactions</FooterLink>
              {!network.isSubnet && (
                <FooterLink href={buildUrl('/sandbox/deploy', network)}>Sandbox</FooterLink>
              )}
              <FooterLink href="https://juiceofbtc.com" target="_blank" rel="noopener noreferrer">
                Juice of BTC
              </FooterLink>
              <FooterLink href="https://explorer.stxer.xyz" target="_blank" rel="noopener noreferrer">
                Stacks L1 explorer
              </FooterLink>
            </Flex>
          </Flex>

          <Flex display="flex" marginLeft={'auto'} flexDirection={'column'} gap="5px">
            <Flex ml={['unset', 'unset', 'auto']} gap={'16px'}>
              <FooterLink
                href="https://github.com/Rapha-btc/juice-explorer/issues/new"
                target="_blank"
                rel="noopener noreferrer nofollow"
              >
                Submit bug or feature request
              </FooterLink>
              <FooterLink
                href="https://github.com/hirosystems/explorer"
                target="_blank"
                rel="noopener noreferrer nofollow"
              >
                Based on the Hiro Stacks Explorer (MIT)
              </FooterLink>
            </Flex>
            {RELEASE_TAG_NAME && (
              <Box marginLeft={'auto'}>
                <FooterLink
                  href={`https://github.com/Rapha-btc/juice-explorer/releases/tag/${RELEASE_TAG_NAME}`}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                >
                  Version {RELEASE_TAG_NAME}
                </FooterLink>
              </Box>
            )}
          </Flex>
        </Flex>
      </Flex>
    </Box>
  );
};
