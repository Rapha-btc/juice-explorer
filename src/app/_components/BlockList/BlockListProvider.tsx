import { ReactNode, useState } from 'react';

import { BlockListContext } from './BlockListContext';

export function BlockListProvider({ children }: { children: ReactNode }) {
  const [isUpdateListLoading, setIsUpdateListLoading] = useState(false);
  // Juice net: each L2 block is its own anchor group, so grouping adds nothing
  const [groupedByBtc, setGroupedByBtc] = useState(false);
  const [liveUpdates, setLiveUpdates] = useState(false);

  return (
    <BlockListContext.Provider
      value={{
        isBlockListLoading: isUpdateListLoading,
        setBlockListLoading: setIsUpdateListLoading,
        groupedByBtc,
        setGroupedByBtc,
        liveUpdates,
        setLiveUpdates,
      }}
    >
      {children}
    </BlockListContext.Provider>
  );
}
