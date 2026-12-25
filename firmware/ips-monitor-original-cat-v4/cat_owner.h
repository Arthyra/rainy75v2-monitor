#ifndef CAT_OWNER_H
#define CAT_OWNER_H
#include <stdint.h>
/* Only GUI owner invokes step/pause. Native callbacks stay stock-delegated. */
int cat_owner_active(void);
int cat_owner_marked(void);
int cat_owner_step(void);
void cat_owner_pause(void);
void cat_owner_key(int key,unsigned raw5,unsigned raw6);
void cat_owner_status(unsigned battery,unsigned charge,unsigned mode);
#endif
