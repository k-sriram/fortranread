program extended_formats_probe
  use iso_fortran_env, only: int32, int64, real32, real64, iostat_end
  implicit none
  integer(kind=1) :: kind_integer_1(16)
  integer(kind=2) :: kind_integer_2(16)
  integer(kind=4) :: kind_integer_4(16)
  integer(kind=8) :: kind_integer_8(16)
  integer(kind=16) :: kind_integer_16(16)
  logical(kind=1) :: kind_logical_1(16)
  logical(kind=2) :: kind_logical_2(16)
  logical(kind=4) :: kind_logical_4(16)
  logical(kind=8) :: kind_logical_8(16)
  logical(kind=16) :: kind_logical_16(16)
  integer :: u, rawunit, ios, count, bytes, rectlen, nrecords, j, k, n
  integer :: integers(16), sizes(8), grid(8,8)
  real(real32) :: singles(16)
  real(real64) :: doubles(16)
  logical(kind=1) :: flag1
  logical(kind=4) :: flags(16)
  character(len=6) :: characters(16), next_value
  character(len=3) :: short_character
  character(len=1) :: tiny_character
  character(len=0) :: empty_character
  character(len=16384) :: raw
  character(len=512) :: records(32)
  character(len=1024) :: path
  character(len=2048) :: format
  character(len=16) :: next_format
  character(len=512) :: message
  character(len=64) :: operation, source, arg, decimal, post, blank, pad, rounding
  call get_command_argument(1, operation)
  call get_command_argument(2, path)
  call get_command_argument(3, source)
  call get_command_argument(4, arg)
  read(arg, *) count
  call get_command_argument(5, decimal)
  call get_command_argument(6, arg)
  read(arg, *) rectlen
  call get_command_argument(7, arg)
  read(arg, *) nrecords
  call get_command_argument(8, post)
  call get_command_argument(12, format)
  message=""
  call get_command_argument(9, blank)
  call get_command_argument(10, pad)
  call get_command_argument(11, rounding)
  if (blank=='') blank='NULL'
  if (pad=='') pad='YES'
  if (rounding=='') rounding='PROCESSOR_DEFINED'
  if (count < 0 .or. count > 16) error stop 'Invalid probe count'
  if (source == 'external') then
    open(newunit=u, file=trim(path), status='old', action='read', form='formatted')
  else
    open(newunit=rawunit, file=trim(path), status='old', action='read', access='stream', form='unformatted')
    inquire(unit=rawunit, size=bytes)
    if (bytes > len(raw)) error stop 'Probe input too long'
    raw = ''
    if (bytes > 0) read(rawunit) raw(:bytes)
    close(rawunit)
    records = ''
    if (source == 'array') then
      if (rectlen < 0 .or. rectlen > 512 .or. nrecords < 0 .or. nrecords > 32) error stop 'Bad record dimensions'
      if (bytes /= rectlen*nrecords) error stop 'Internal array size mismatch'
      do j=1,nrecords
        records(j)(:rectlen) = raw((j-1)*rectlen+1:j*rectlen)
      end do
    end if
  end if
  kind_integer_1 = 99
  kind_integer_2 = 99
  kind_integer_4 = 99
  kind_integer_8 = 99
  kind_integer_16 = 99
  kind_logical_1 = .true.
  kind_logical_2 = .true.
  kind_logical_4 = .true.
  kind_logical_8 = .true.
  kind_logical_16 = .true.
  integers = 99
  singles = 99.0_real32
  doubles = 99.0_real64
  flags = .true.
  flag1 = .true.
  characters = 'INIT  '
  short_character = 'INI'
  tiny_character = 'I'
  empty_character = ''
  n = 2
  sizes = 2
  grid = 99
  select case(trim(operation))
  case('integer_1')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_1(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_1(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_1(:count)
    end select
  case('integer_2')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_2(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_2(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_2(:count)
    end select
  case('integer_4')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_4(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_4(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_4(:count)
    end select
  case('integer_8')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_8(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_8(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_8(:count)
    end select
  case('integer_16')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_16(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_16(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_integer_16(:count)
    end select
  case('logical_1')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_1(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_1(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_1(:count)
    end select
  case('logical_2')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_2(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_2(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_2(:count)
    end select
  case('logical_4')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_4(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_4(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_4(:count)
    end select
  case('logical_8')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_8(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_8(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_8(:count)
    end select
  case('logical_16')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_16(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_16(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        kind_logical_16(:count)
    end select
  case('all_types')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1),doubles(1),flags(1),characters(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1),doubles(1),flags(1),characters(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1),doubles(1),flags(1),characters(1)
    end select
  case('integers')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(:count)
    end select
  case('singles')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        singles(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        singles(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        singles(:count)
    end select
  case('doubles')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(:count)
    end select
  case('logicals')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        flags(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        flags(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        flags(:count)
    end select
  case('characters')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        characters(:count)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        characters(:count)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        characters(:count)
    end select
  case('i_r')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1), doubles(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1), doubles(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1), doubles(1)
    end select
  case('r_i')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(1), integers(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(1), integers(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(1), integers(1)
    end select
  case('r4_r8')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        singles(1), doubles(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        singles(1), doubles(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        singles(1), doubles(1)
    end select
  case('r8_r4')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(1), singles(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(1), singles(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        doubles(1), singles(1)
    end select
  case('i_c')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1), characters(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1), characters(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        integers(1), characters(1)
    end select
  case('c_i')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        characters(1), integers(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        characters(1), integers(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        characters(1), integers(1)
    end select
  case('logical_kinds')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        flag1, flags(1)
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        flag1, flags(1)
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        flag1, flags(1)
    end select
  case('charsizes')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        short_character, characters(1), tiny_character
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        short_character, characters(1), tiny_character
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        short_character, characters(1), tiny_character
    end select
  case('char0')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        empty_character
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        empty_character
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        empty_character
    end select
  case('dependent')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        n, (integers(j),j=1,max(0,n))
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        n, (integers(j),j=1,max(0,n))
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        n, (integers(j),j=1,max(0,n))
    end select
  case('nested')
    select case(trim(source))
    case('external')
      read(u, fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        n, (sizes(k),(grid(j,k),j=1,max(0,sizes(k))),k=1,max(0,n))
    case('scalar')
      read(raw(:bytes), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        n, (sizes(k),(grid(j,k),j=1,max(0,sizes(k))),k=1,max(0,n))
    case('array')
      read(records(:nrecords)(:rectlen), fmt=trim(format), decimal=decimal, blank=blank, &
        pad=pad, round=rounding, iostat=ios, iomsg=message) &
        n, (sizes(k),(grid(j,k),j=1,max(0,sizes(k))),k=1,max(0,n))
    end select
  case default
    error stop 'Unknown probe operation'
  end select
  call condition('first_condition', ios)
  print '(A,I0)', 'first_iostat ',ios
  if (ios/=0) call hex_value('first_message',trim(message))
  if (ios == 0) then
    select case(trim(operation))
    case('integer_1')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,kind_integer_1(j)
      end do
    case('integer_2')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,kind_integer_2(j)
      end do
    case('integer_4')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,kind_integer_4(j)
      end do
    case('integer_8')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,kind_integer_8(j)
      end do
    case('integer_16')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,kind_integer_16(j)
      end do
    case('logical_1')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,merge(1,0,kind_logical_1(j))
      end do
    case('logical_2')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,merge(1,0,kind_logical_2(j))
      end do
    case('logical_4')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,merge(1,0,kind_logical_4(j))
      end do
    case('logical_8')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,merge(1,0,kind_logical_8(j))
      end do
    case('logical_16')
      do j=1,count
        print '(A,I0,1X,I0)','value_',j,merge(1,0,kind_logical_16(j))
      end do
    case('all_types')
      call integer_value(1,integers(1))
      call double_value(2,doubles(1))
      call logical_value(3,flags(1))
      call character_value(4,characters(1))
    case('integers')
      do j=1,count
        call integer_value(j, integers(j))
      end do
    case('singles')
      do j=1,count
        call single_value(j, singles(j))
      end do
    case('doubles')
      do j=1,count
        call double_value(j, doubles(j))
      end do
    case('logicals')
      do j=1,count
        call logical_value(j, flags(j))
      end do
    case('characters')
      do j=1,count
        call character_value(j, characters(j))
      end do
    case('i_r','i_c')
      call integer_value(1, integers(1))
      if (operation=='i_r') call double_value(2, doubles(1))
      if (operation=='i_c') call character_value(2, characters(1))
    case('r_i','c_i')
      if (operation=='r_i') call double_value(1, doubles(1))
      if (operation=='c_i') call character_value(1, characters(1))
      call integer_value(2, integers(1))
    case('r4_r8')
      call single_value(1, singles(1))
      call double_value(2, doubles(1))
    case('r8_r4')
      call double_value(1, doubles(1))
      call single_value(2, singles(1))
    case('logical_kinds')
      call logical_value(1, logical(flag1,kind=4))
      call logical_value(2, flags(1))
    case('charsizes')
      call character_value(1, short_character)
      call character_value(2, characters(1))
      call character_value(3, tiny_character)
    case('char0')
      call character_value(1, empty_character)
    case('dependent')
      call integer_value(1,n)
      do j=1,max(0,n)
        call integer_value(j+1,integers(j))
      end do
    case('nested')
      call integer_value(1,n)
      do k=1,max(0,n)
        call integer_value(10*k,sizes(k))
        do j=1,max(0,sizes(k))
          call integer_value(10*k+j,grid(j,k))
        end do
      end do
    end select
  end if
  if (post=='rewind' .and. source=='external') rewind(u)
  if (post=='backspace' .and. source=='external') backspace(u)
  next_format='(A6)'
  if (post=='tab') next_format='(T1,A6)'
  if (ios==0 .or. post=='rewind') then
    select case(trim(source))
    case('external')
      next_value='NEXT  '
      read(u, trim(next_format), iostat=ios) next_value
    case('scalar')
      next_value='NEXT  '
      read(raw(:bytes), trim(next_format), iostat=ios) next_value
    case('array')
      next_value='NEXT  '
      read(records(:nrecords)(:rectlen), trim(next_format), iostat=ios) next_value
    end select
    call condition('next_condition',ios)
    if (ios==0) call hex_value('next_hex',next_value)
  end if
  if (source=='external') close(u)
contains
  subroutine condition(label, status)
    character(len=*),intent(in)::label
    integer,intent(in)::status
    if(status==0)then
      print '(A)',label//' OK'
    else if(status==iostat_end)then
      print '(A)',label//' EOF'
    else
      print '(A)',label//' ERROR'
    end if
  end subroutine
  subroutine integer_value(index,value)
    integer,intent(in)::index,value
    print '(A,I0,1X,I0)','value_',index,value
  end subroutine
  subroutine single_value(index,value)
    integer,intent(in)::index
    real(real32),intent(in)::value
    print '(A,I0,1X,Z8.8)','value_',index,transfer(value,0_int32)
  end subroutine
  subroutine double_value(index,value)
    integer,intent(in)::index
    real(real64),intent(in)::value
    print '(A,I0,1X,Z16.16)','value_',index,transfer(value,0_int64)
  end subroutine
  subroutine logical_value(index,value)
    integer,intent(in)::index
    logical(kind=4),intent(in)::value
    print '(A,I0,1X,I0)','value_',index,merge(1,0,value)
  end subroutine
  subroutine character_value(index,value)
    integer,intent(in)::index
    character(len=*),intent(in)::value
    character(len=32)::label
    write(label,'(A,I0)')'value_',index
    call hex_value(trim(label),value)
  end subroutine
  subroutine hex_value(label,value)
    character(len=*),intent(in)::label,value
    character(len=1024)::hex
    integer::position
    hex=''
    do position=1,len(value)
      write(hex(2*position-1:2*position),'(Z2.2)')iachar(value(position:position))
    end do
    print '(A)',label//' hex:'//trim(hex)
  end subroutine
end program extended_formats_probe
